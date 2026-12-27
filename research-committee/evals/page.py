"""把保存的 32 个案例写进网页。改了记录或流程后重新运行：python -m evals.page"""
import json
from pathlib import Path

from committee.llm import Client
from committee.pipeline import committee, single
from evals.cases import ASSETS, EXPECTED, build

ROOT = Path(__file__).resolve().parent.parent


def main():
    snap = json.loads((ROOT / "data/snapshot.json").read_text(encoding="utf-8"))
    client = Client(ROOT / "data/records-eval.jsonl")
    cases = {}
    for asset in ASSETS:
        for fault in EXPECTED:
            case = build(snap, asset, fault)
            team, solo = committee(client, case), single(client, case)
            keep = ("action", "weight", "reason", "claims", "issues")
            cases[case["id"]] = dict(
                evidence=[[e["id"], e["name"], e["value"], e["unit"], e["as_of"], e["source"]] for e in case["evidence"]],
                people=[dict(role=c["role"], **{k: c["output"][k] for k in keep}) for c in team["calls"]],
                gate=team["gate"], solo=dict(role="单人对照", **{k: solo["final"][k] for k in keep}))
    data = json.dumps(dict(assets=ASSETS, faults=list(EXPECTED), cases=cases), ensure_ascii=False).replace("<", "\\u003c")
    template = (ROOT / "evals/page.html").read_text(encoding="utf-8")
    (ROOT / "index.html").write_text(template.replace("/*DATA*/null", data), encoding="utf-8")


if __name__ == "__main__":
    main()
