"""人工审批。没有人签字，结论就停在“待人工审批”；这里也只记录决定，不会下单。

python -m committee.decide AAVE              查看投委会结论
python -m committee.decide AAVE --approve --by 张三 --reason "同意维持"
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from committee.llm import Client
from committee.pipeline import committee
from evals.cases import ASSETS, EXPECTED, build

ROOT = Path(__file__).resolve().parent.parent


def sign(gate, approve, by, reason):
    if not by.strip() or not reason.strip():
        raise ValueError("审批要写清是谁、为什么")
    status = "已批准" if approve else "已驳回"
    if approve and gate["action"] == "暂缓":
        if gate["forced_cut"] is None:
            raise ValueError("结论是暂缓，先核实材料再重新分析，不能直接批准")
        status = f'只批准降到 {gate["forced_cut"]}%，其余暂缓'
    return dict(gate, status=status, by=by, reason=reason,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("asset", choices=ASSETS)
    ap.add_argument("--fault", choices=list(EXPECTED), default="正常")
    choice = ap.add_mutually_exclusive_group()
    choice.add_argument("--approve", action="store_true")
    choice.add_argument("--reject", action="store_true")
    ap.add_argument("--by", default="")
    ap.add_argument("--reason", default="")
    args = ap.parse_args()
    snap = json.loads((ROOT / "data/snapshot.json").read_text(encoding="utf-8"))
    case = build(snap, args.asset, args.fault)
    result = committee(Client(ROOT / "data/records-eval.jsonl"), case)
    for c in result["calls"]:
        print(f'{c["role"]}：{c["output"]["action"]} {c["output"]["weight"]}%  {c["output"]["reason"]}\n')
    decision = result["gate"]
    if args.approve or args.reject:
        decision = sign(decision, args.approve, args.by, args.reason)
        with (ROOT / "decisions.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(dict(case=case["id"], **decision), ensure_ascii=False) + "\n")
    print("门禁结果：", json.dumps(decision, ensure_ascii=False))


if __name__ == "__main__":
    main()
