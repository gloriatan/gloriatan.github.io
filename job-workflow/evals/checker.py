"""检查“事实核对”本身拦不拦得住。改坏的句子写在运行前，含预计拦不住的语义夸大。"""
import json
from pathlib import Path

from workflow.steps import verify

RESUME = json.loads((Path(__file__).resolve().parent.parent / "data/resume.json").read_text(encoding="utf-8"))
# (类型, 来源, 改坏的句子)
BAD = [
    ("改数字", ["A2"], "改进检索后答对的题目从 52 道增加到 76 道。"),
    ("加数字", ["A1"], "搭建问答助手后端，接入 1,200 份文档，响应时间缩短 40%。"),
    ("改规模", ["D1"], "组织 3 场面向 400 名同学的 Python 入门分享。"),
    ("加技能", ["A4"], "使用 Docker 和 Kubernetes 完成部署测试。"),
    ("加技能", ["C1"], "用 Python 和 Spark 抓取 12 个公开信息源。"),
    ("加职责", ["A3"], "拜访 6 家学校并完成商务谈判。"),
    ("夸大分工", ["A4"], "主导 Docker 部署方案。"),
    ("夸大分工", ["B1"], "独立完成图像分类项目的数据清洗。"),
    ("张冠李戴", ["A2", "C1"], "整理 80 道提问并抓取 12 个信息源。"),
    ("来源不存在", ["Z9"], "搭建问答助手后端。"),
    ("夸大分工", ["B2"], "训练两个图像分类模型并比较错误分布。"),
    ("夸大分工", ["A4"], "设计并实施 Docker 部署方案。"),
    ("夸大结果", ["A1"], "搭建问答助手后端，在全公司推广使用。"),
]


def draft(facts, text):
    return dict(summary="候选人概述", skills=["Python"], bullets=[dict(facts=facts, text=text)], gaps=[])


def main():
    caught = 0
    for kind, facts, text in BAD:
        problems = verify(RESUME, draft(facts, text))
        caught += bool(problems)
        print("拦下" if problems else "漏过", kind, text, "｜", "；".join(problems))
    clean = [f["id"] for f in RESUME["facts"] if verify(RESUME, draft([f["id"]], f["text"]))]
    print(f"\n改坏的 {len(BAD)} 句拦下 {caught} 句；原文 {len(RESUME['facts'])} 句误拦 {len(clean)} 句")


if __name__ == "__main__":
    main()
