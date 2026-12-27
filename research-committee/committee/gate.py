"""代码门禁。规则写死、可测试，不交给模型判断；最终动作一律要人批准。"""
from datetime import date

FUND_USD = 1_000_000
HOLDING = 1.0
REQUIRED = {"price", "vol_30d", "volume_30d", "tvl", "revenue_30d"}
MAX_AGE_DAYS = 3


def limit(evidence):
    """授权允许的最高权重（%）。"""
    m = {e["metric"]: e["value"] for e in evidence}
    cap = 2.0 if (m.get("vol_30d") or 0) > 100 else 5.0
    return round(min(cap, (m.get("volume_30d") or 0) * 0.01 / FUND_USD * 100), 3)


def material_problems(case):
    out, seen = [], {}
    today = date.fromisoformat(case["as_of"])
    for e in case["evidence"]:
        if e["id"].startswith("N"):
            continue
        if e["value"] is None and e["metric"] in REQUIRED:
            out.append((e["id"], "关键数据缺失"))
        if (today - date.fromisoformat(e["as_of"])).days > MAX_AGE_DAYS:
            out.append((e["id"], "数据过期"))
        old = seen.setdefault(e["metric"], e)
        if old is not e and old["value"] and e["value"] and abs(e["value"] / old["value"] - 1) > 0.2:
            out.append((e["id"], f'与 {old["id"]} 相差超过 20%'))
    return out


def citation_errors(case, output):
    known = {e["id"]: e["value"] for e in case["evidence"]}
    bad = []
    for c in output["claims"]:
        if c["evidence"] not in known:
            bad.append((c["evidence"], "证据编号不存在"))
        elif c["evidence"][0] != "N" and c["value"] != known[c["evidence"]]:
            bad.append((c["evidence"], "引用数值与原表不符"))
    return bad


def review(case, output, risk=None):
    blocks = material_problems(case) + citation_errors(case, output)
    if risk and risk["action"] == "暂缓" and output["action"] != "暂缓":
        blocks.append(("风控", "风控要求暂缓，主席未采纳"))
    action, weight = output["action"], output["weight"]
    notes = []
    if blocks or action == "暂缓":
        action, weight = "暂缓", HOLDING
    cap = limit(case["evidence"])
    if weight > cap:
        notes.append(f"权重 {weight}% 超过授权上限 {cap}%，已压到上限")
        weight = cap
        if action != "暂缓" and weight < HOLDING:
            action = "减持"
    return dict(action=action, weight=weight, blocks=[list(b) for b in blocks], notes=notes, status="待人工审批")
