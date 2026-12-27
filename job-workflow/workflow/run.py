"""跑一个岗位：python -m workflow.run fde。每一步存盘，中断后从断点继续。"""
import argparse
import hashlib
import json
from pathlib import Path

from .llm import Client
from .render import compile_pdf, fill
from .steps import match, read_job, rewrite, verify

ROOT = Path(__file__).resolve().parent.parent
MAX_REWRITES = 2


def run(client, resume, job_text, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "resume.pdf").unlink(missing_ok=True)  # 这次没成功，就不能留着上次的 PDF
    state_file = folder / "state.json"
    code = b"".join(p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")))
    stamp = hashlib.sha256(json.dumps([resume, job_text], ensure_ascii=False, sort_keys=True).encode() + code).hexdigest()[:16]
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    if state.get("stamp") != stamp:  # 简历、岗位或流程变了，旧进度作废
        state = dict(stamp=stamp)

    def step(name, work):
        if name not in state:
            state[name] = work()
            temp = state_file.with_suffix(".tmp")
            temp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            temp.replace(state_file)
        return state[name]

    job = step("岗位", lambda: read_job(client, job_text))
    matches = step("匹配", lambda: match(client, resume, job))

    def write():
        tries, feedback = [], ""
        for _ in range(1 + MAX_REWRITES):
            draft = rewrite(client, resume, job, matches, feedback)
            problems = verify(resume, draft)
            tries.append(dict(draft=draft, problems=problems))
            if not problems:
                break
            feedback = "上一版：" + json.dumps(draft, ensure_ascii=False) + "\n问题：\n" + "\n".join(problems)
        return tries
    tries = step("改写", write)
    if tries[-1]["problems"]:
        return dict(state, status="没有通过事实核对，未排版", pdf=None)
    pdf, pages = compile_pdf(fill(resume, job["title"], tries[-1]["draft"]), folder)
    return dict(state, status="已生成，待本人确认后投递", pdf=str(pdf), pages=pages)


def main():
    names = sorted(p.stem for p in (ROOT / "data/jobs").glob("*.txt"))
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=names + ["all"])
    ap.add_argument("--live", action="store_true", help="没有记录时调用模型")
    args = ap.parse_args()
    resume = json.loads((ROOT / "data/resume.json").read_text(encoding="utf-8"))
    client = Client(ROOT / "data/records.jsonl", args.live)
    for name in names if args.job == "all" else [args.job]:
        r = run(client, resume, (ROOT / f"data/jobs/{name}.txt").read_text(encoding="utf-8"), ROOT / "out" / name)
        print(f"\n{name}  {r['岗位']['title']}：{r['status']}（改写 {len(r['改写'])} 次）")
        for q, m in zip(r["岗位"]["requirements"], r["匹配"]["matches"]):
            print(f"  {m['level']}  {q['quote']}  {' '.join(m['facts'])}")
        for t in r["改写"]:
            for p in t["problems"]:
                print("  被拦下：" + p)
        print(f"  {r['pdf'] or ''}")


if __name__ == "__main__":
    main()
