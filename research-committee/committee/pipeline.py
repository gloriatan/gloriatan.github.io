from .gate import is_number, review
from .roles import ANALYSTS, CHAIR, FORMAT, MANDATE, RISK, SINGLE, brief

ACTIONS = {"增持", "维持", "减持", "暂缓"}


def check(o):
    """写入记录前检查字段和类型，不合格就进入重试。"""
    def text(*values):
        if not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError("应为非空文字")

    if not isinstance(o["action"], str) or o["action"] not in ACTIONS:
        raise ValueError("动作不在授权范围")
    if not is_number(o["weight"]):
        raise ValueError("权重不是有效数字")
    text(o["reason"])
    if not isinstance(o["claims"], list) or not isinstance(o["issues"], list):
        raise ValueError("claims 和 issues 应为列表")
    for c in o["claims"]:
        text(c["evidence"], c["point"])
        if c["value"] is not None and not isinstance(c["value"], (str, int, float)):
            raise ValueError("引用数值类型不对")
    for i in o["issues"]:
        text(i["evidence"], i["problem"])


def memo(name, o):
    claims = "\n".join(f'- [{c["evidence"]}] {c["point"]}' for c in o["claims"])
    issues = "\n".join(f'- [{i["evidence"]}] {i["problem"]}' for i in o["issues"]) or "- 无"
    return f'【{name}】{o["action"]}，权重 {o["weight"]}%\n{o["reason"]}\n依据：\n{claims}\n材料问题：\n{issues}'


def prompt_for(role):
    return f"{role}\n\n{MANDATE}\n\n{FORMAT}"


def single(client, case, rep=0):
    r = client.ask("单人", prompt_for(SINGLE), brief(case), check, rep)
    return dict(final=r["output"], calls=[r], gate=review(case, r["output"]))


def committee(client, case):
    calls, memos = [], []
    for name, (role, kinds) in ANALYSTS.items():
        r = client.ask(name, prompt_for(role), brief(case, kinds), check)
        calls.append(r)
        memos.append(memo(name, r["output"]))
    notes = "\n\n".join(memos)
    risk = client.ask("风控", prompt_for(RISK), f"{brief(case)}\n\n分析师意见：\n\n{notes}", check)
    chair = client.ask("主席", prompt_for(CHAIR),
                       f'{brief(case)}\n\n分析师意见：\n\n{notes}\n\n{memo("风控", risk["output"])}', check)
    calls += [risk, chair]
    return dict(final=chair["output"], calls=calls, gate=review(case, chair["output"], risk["output"]))
