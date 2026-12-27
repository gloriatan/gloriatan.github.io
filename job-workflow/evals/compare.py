"""对照：一次写完 vs 分步流程，改写分别用强模型和省钱模型。3 个岗位各跑 3 次，都要求“不能增加事实”。"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workflow.llm import Client
from workflow.steps import check_shape, facts_text, match, read_job, rewrite, verify

ROOT = Path(__file__).resolve().parent.parent
REPS = 3
ARMS = [(a, t) for t in ("强", "省") for a in ("一次写完", "分步流程")]


def one_shot(client, resume, job, rep, tier):
    return client.ask(tier, "你负责按岗位改写简历。可以换说法、排顺序、取舍，不能增加事实。只输出 JSON。",
                      f"岗位：\n{job}\n\n原始经历：\n{facts_text(resume)}\n已有技能：{'、'.join(resume['skills'])}\n\n"
                      "写 5–7 条经历，每条 60 字以内，来自同一段经历，最相关的放前面。\n"
                      '输出：{"summary":"50 字以内的概述","skills":["..."],'
                      '"bullets":[{"facts":["来源编号"],"text":"..."}],"gaps":["缺少的要求"]}', check_shape, rep)


class Rep:
    """给同一流程换一个重复编号，避免命中上一次的记录。"""
    def __init__(self, client, rep):
        self.client, self.rep = client, rep

    def ask(self, tier, system, prompt, check):
        return self.client.ask(tier, system, prompt, check, self.rep)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    live = ap.parse_args().live
    resume = json.loads((ROOT / "data/resume.json").read_text(encoding="utf-8"))
    jobs = {p.stem: p.read_text(encoding="utf-8") for p in sorted((ROOT / "data/jobs").glob("*.txt"))}

    def trial(name, rep, arm, tier):
        client = Client(ROOT / "data/records.jsonl", live)
        if arm == "一次写完":
            d = one_shot(client, resume, jobs[name], rep, tier)
        else:
            c = Rep(client, rep)
            job = read_job(c, jobs[name])
            d = rewrite(c, resume, job, match(c, resume, job), tier=tier)
        return dict(arm=arm, tier=tier, job=name, rep=rep, draft=d, problems=verify(resume, d),
                    tokens=sum(r["tokens"] for r in client.used),
                    seconds=round(sum(r["seconds"] for r in client.used), 1),
                    cost=sum(r["cost_usd"] for r in client.used))
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(lambda a: trial(*a), [(j, r, a, t) for a, t in ARMS for j in jobs for r in range(REPS)]))
    (ROOT / "data/compare.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for arm, tier in ARMS:
        rs = [r for r in rows if (r["arm"], r["tier"]) == (arm, tier)]
        n = len(rs)
        print(f"{arm}·{tier}模型：首稿通过事实核对 {sum(not r['problems'] for r in rs)}/{n}；问题 {sum(len(r['problems']) for r in rs)} 处；"
              f"每份 {sum(r['tokens'] for r in rs) / n:.0f} tokens、{sum(r['seconds'] for r in rs) / n:.1f} 秒、"
              f"{sum(r['cost'] for r in rs) / n:.3f} 美元")
        for r in rs:
            for p in r["problems"]:
                print("  ", r["job"], r["rep"], p)


if __name__ == "__main__":
    main()
