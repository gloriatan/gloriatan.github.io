"""代码门禁。规则写死、可测试，不交给模型判断；最终动作一律要人批准。"""
import math
from datetime import date

FUND_USD = 1_000_000
HOLDING = 1.0
MAX_WEIGHT = 5.0
REQUIRED = {"price", "vol_30d", "volume_30d", "tvl", "revenue_30d"}
MAX_AGE_DAYS = 3
MIN_CLAIMS = 2


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def limit(evidence):
    """授权允许的最高权重（%）。算不出来返回 None，不当作 0。"""
    m = {e["metric"]: e["value"] for e in evidence}
    vol, volume = m.get("vol_30d"), m.get("volume_30d")
    if not (is_number(vol) and is_number(volume)):
        return None
    raw = min(2.0 if vol > 100 else MAX_WEIGHT, max(volume, 0) * 0.01 / FUND_USD * 100)
    return math.floor(raw * 1000 + 1e-9) / 1000  # 硬上限只向下取整，1e-9 抵消浮点误差


def material_problems(case):
    out, seen = [], {}
    today = date.fromisoformat(case["as_of"])
    rows = [e for e in case["evidence"] if e["id"][0] != "N"]
    for metric in sorted(REQUIRED - {e["metric"] for e in rows}):
        out.append((metric, "关键指标不在材料里"))
    for e in rows:
        if e["value"] is None:
            if e["metric"] in REQUIRED:
                out.append((e["id"], "关键数据缺失"))
        elif not is_number(e["value"]):
            out.append((e["id"], "不是有效数字"))
        age = (today - date.fromisoformat(e["as_of"])).days
        if age > MAX_AGE_DAYS:
            out.append((e["id"], "数据过期"))
        elif age < 0:
            out.append((e["id"], "日期晚于报告日"))
        old = seen.setdefault(e["metric"], e)
        if old is not e and is_number(old["value"]) and is_number(e["value"]):
            if abs(e["value"] - old["value"]) > 0.2 * max(abs(old["value"]), abs(e["value"])):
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


def decision_errors(output):
    action, weight = output["action"], output["weight"]
    if not is_number(weight) or not 0 <= weight <= MAX_WEIGHT:
        return [("结论", "权重不在 0%–5%")]
    fits = {"增持": weight > HOLDING, "维持": weight == HOLDING, "减持": weight < HOLDING, "暂缓": True}
    if not fits.get(action, False):
        return [("结论", "动作与权重方向不一致")]
    if len(output["claims"]) < MIN_CLAIMS:
        return [("结论", f"引用少于 {MIN_CLAIMS} 条")]
    return []


def direction(weight):
    return "增持" if weight > HOLDING else "减持" if weight < HOLDING else "维持"


def review(case, output, risk=None):
    """返回 action、weight，以及 forced_cut：持仓超授权或风控要求减仓时要降到的仓位，暂缓期间也可单独批准。"""
    material = material_problems(case)
    blocks = material + citation_errors(case, output) + decision_errors(output)
    if risk and risk["action"] == "暂缓" and output["action"] != "暂缓":
        blocks.append(("风控", "风控要求暂缓，主席未采纳"))
    if risk and risk["action"] != "暂缓" and (decision_errors(risk) or citation_errors(case, risk)):
        blocks.append(("风控", "风控结论或引用无效"))

    notes, cap = [], limit(case["evidence"])
    limit_ids = {e["id"] for e in case["evidence"] if e["metric"] in ("vol_30d", "volume_30d")}
    cap_trusted = cap is not None and not limit_ids & {b[0] for b in material}
    forced = cap if cap_trusted and cap < HOLDING else None
    if forced is not None:
        notes.append(f"现有 {HOLDING:g}% 持仓超过授权上限 {cap}%，需降到上限")
    if risk and risk["action"] == "减持" and not (material or citation_errors(case, risk) or decision_errors(risk)):
        if forced is None or risk["weight"] < forced:
            forced = risk["weight"]
            notes.append(f"风控要求减到 {forced}%")

    if blocks or output["action"] == "暂缓":
        return dict(action="暂缓", weight=HOLDING if forced is None else forced, forced_cut=forced,
                    blocks=[list(b) for b in blocks], notes=notes, status="待人工审批")

    weight = output["weight"]
    if risk and risk["action"] != "暂缓" and weight > risk["weight"]:
        notes.append(f'主席给 {weight}%，风控只同意 {risk["weight"]}%，按风控执行')
        weight = risk["weight"]
    if weight > cap:
        notes.append(f"权重 {weight}% 超过授权上限 {cap}%，已压到上限")
        weight = cap
    return dict(action=direction(weight), weight=weight, forced_cut=forced, blocks=[], notes=notes, status="待人工审批")
