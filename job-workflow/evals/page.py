"""把三个岗位的结果写进网页和样例 PDF：python -m evals.page"""
import json
import shutil

from workflow.llm import Client
from workflow.run import ROOT, run


def main():
    resume = json.loads((ROOT / "data/resume.json").read_text(encoding="utf-8"))
    client, jobs = Client(ROOT / "data/records.jsonl"), []
    (ROOT / "samples").mkdir(exist_ok=True)
    for path in sorted((ROOT / "data/jobs").glob("*.txt"), key=lambda p: ["fde", "eval", "data"].index(p.stem)):
        r = run(client, resume, path.read_text(encoding="utf-8"), ROOT / "out" / path.stem)
        shutil.copy(r["pdf"], ROOT / f"samples/{path.stem}.pdf")
        jobs.append(dict(id=path.stem, title=r["岗位"]["title"], tries=r["改写"],
                         rows=[dict(quote=q["quote"], **m) for q, m in zip(r["岗位"]["requirements"], r["匹配"]["matches"])]))
    data = json.dumps(dict(facts={f["id"]: f for f in resume["facts"]}, jobs=jobs), ensure_ascii=False).replace("<", "\\u003c")
    page = (ROOT / "evals/page.html").read_text(encoding="utf-8").replace("/*DATA*/null", data)
    (ROOT / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
