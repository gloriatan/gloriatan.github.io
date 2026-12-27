"""四步：读岗位、匹配、改写、事实核对。前三步用模型，第四步只用代码。"""
import json
import re

LEVELS = ("符合", "部分符合", "没有依据")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read_job(client, job):
    """省钱的模型把岗位拆成要求清单。每条要求必须能在原文里找到。"""
    def check(o):
        need(isinstance(o["title"], str) and o["title"].strip() and 3 <= len(o["requirements"]) <= 8, "要求应为 3–8 条")
        for r in o["requirements"]:
            need(isinstance(r["quote"], str) and r["quote"].strip() and r["quote"] in job, f"原文里找不到：{r['quote']}")
    return client.ask("省", "你负责把招聘启事拆成结构化信息，只摘录，不推测。只输出 JSON。",
                      job + '\n\n逐条列出“要求”部分的每一条。输出：'
                      '{"title":"岗位名","requirements":[{"quote":"逐字摘录，不含序号和句末标点"}]}', check)


def match(client, resume, job):
    """每条要求对应哪些经历；没有依据就写没有。"""
    ids = {f["id"] for f in resume["facts"]}

    def check(o):
        need(len(o["matches"]) == len(job["requirements"]), "每条要求都要有结果")
        for m in o["matches"]:
            need(m["level"] in LEVELS, "level 不合法")
            need(isinstance(m["reason"], str), "缺说明")
            need(texts(m["facts"]) and set(m["facts"]) <= ids, "引用了不存在的经历")
            need((m["level"] == "没有依据") == (not m["facts"]), "符合要有经历，没有依据就不能引用")
    return client.ask("强", "你负责核对岗位要求与候选人经历，宁可说没有依据，也不要替候选人圆。只输出 JSON。",
                      f"经历：\n{facts_text(resume)}\n技能：{'、'.join(resume['skills'])}\n\n要求：\n"
                      + "\n".join(f"{i + 1}. {r['quote']}" for i, r in enumerate(job["requirements"]))
                      + '\n\n参与、协助、由他人负责的部分，最多算“部分符合”。按顺序输出：'
                      '{"matches":[{"level":"符合|部分符合|没有依据","facts":["经历编号"],"reason":"30 字以内"}]}', check)


def rewrite(client, resume, job, matches, feedback="", tier="强"):
    """按岗位重写经历，每条都带来源编号。"""
    plan = "\n".join(f"- {r['quote']}：{m['level']} {','.join(m['facts'])}"
                     for r, m in zip(job["requirements"], matches["matches"]))
    return client.ask(tier, "你负责按岗位改写简历。可以换说法、排顺序、取舍，不能增加事实。只输出 JSON。",
                      f"岗位：{job['title']}\n匹配：\n{plan}\n\n原始经历：\n{facts_text(resume)}\n"
                      f"已有技能：{'、'.join(resume['skills'])}\n\n"
                      "写 5–7 条经历，每条 60 字以内，来自同一段经历，最相关的放前面。数字照抄原文。"
                      "原文写参与、协助或由他人负责的，不能写成本人负责。没有依据的要求放进 gaps，不要写进简历。\n"
                      '输出：{"summary":"50 字以内的概述","skills":["从已有技能里选"],'
                      '"bullets":[{"facts":["来源编号"],"text":"..."}],"gaps":["缺少的要求"]}'
                      + (f"\n\n上一版没有通过核对，请改正：\n{feedback}" if feedback else ""), check_shape)


def texts(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def check_shape(o):
    need(isinstance(o["summary"], str) and o["summary"], "缺概述")
    need(texts(o["skills"]) and texts(o["gaps"]), "skills 和 gaps 应为文字列表")
    need(1 <= len(o["bullets"]) <= 8, "经历条数不对")
    for b in o["bullets"]:
        need(isinstance(b["text"], str) and b["text"].strip() and texts(b["facts"]), "经历格式不对")


def facts_text(resume):
    return "\n".join(f"[{f['id']}] {f['group']}：{f['text']}" for f in resume["facts"])


# —— 事实核对：纯代码 ——

TERMS = ("Kubernetes", "K8s", "Spark", "Flink", "Hadoop", "TensorFlow", "PyTorch", "Java", "Go", "Kafka", "Airflow",
         "预训练", "分布式训练", "论文", "商务谈判", "谈判", "带队", "团队管理", "TB 级", "TB级")
CLAIMS = ("独立", "主导", "牵头", "带领", "全权", "负责人", "精通", "资深", "熟练")


def numbers(text):
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def has(term, text):
    if term.isascii():
        return re.search(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", text, re.I) is not None
    return term in text


def verify(resume, draft):
    """返回问题清单，空列表才能进入排版。"""
    facts = {f["id"]: f for f in resume["facts"]}
    out = []

    def compare(where, text, source):
        extra = numbers(text) - numbers(source)
        if extra:
            out.append(f"{where}：原文没有数字 {'、'.join(sorted(extra))}")
        for t in TERMS + CLAIMS:
            if has(t, text) and not has(t, source):
                out.append(f"{where}：原文没有“{t}”")

    for i, b in enumerate(draft["bullets"], 1):
        where = f"第 {i} 条"
        if not b["facts"] or not set(b["facts"]) <= set(facts):
            out.append(f"{where}：来源编号缺失或不存在")
            continue
        used = [facts[f] for f in b["facts"]]
        if len({f["group"] for f in used}) > 1:
            out.append(f"{where}：把不同经历合成了一条")
        compare(where, b["text"], " ".join(f["group"] + f["text"] for f in used))
    everything = json.dumps(resume, ensure_ascii=False)
    compare("概述", draft["summary"], everything)
    extra = [s for s in draft["skills"] if s not in resume["skills"]]
    if extra:
        out.append(f"技能：原简历没有 {'、'.join(extra)}")
    return out
