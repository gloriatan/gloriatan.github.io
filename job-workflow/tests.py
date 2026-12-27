import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evals.checker import BAD, RESUME, draft
from workflow.llm import Client
from workflow.render import compile_pdf, fill, tex
from workflow.run import ROOT, run
from workflow.steps import check_shape, read_job, verify

JOB = (ROOT / "data/jobs/fde.txt").read_text(encoding="utf-8")


class FakeClient:
    """按顺序给出准备好的回答，并记录被问了几次。"""
    def __init__(self, *answers):
        self.answers, self.asked, self.prompts = list(answers), 0, []

    def ask(self, tier, system, prompt, check, rep=0):
        self.asked += 1
        self.prompts.append(prompt)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        check(a)
        return a


REQS = dict(title="工程师", requirements=[dict(quote=q) for q in ("熟练使用 Python", "做过检索增强问答", "有 Kubernetes")])
MATCH = dict(matches=[dict(level="符合", facts=["A1"], reason=""), dict(level="符合", facts=["A1"], reason=""),
                      dict(level="没有依据", facts=[], reason="")])
GOOD = draft(["A1"], "用 Python 搭建内部资料问答助手后端。")
WRONG = draft(["A1"], "用 Python 搭建后端，速度提升 40%。")


class VerifyTest(unittest.TestCase):
    def test_original_facts_pass(self):
        for f in RESUME["facts"]:
            self.assertEqual(verify(RESUME, draft([f["id"]], f["text"])), [])

    def test_known_bad_sentences(self):
        caught = [bool(verify(RESUME, draft(facts, text))) for _, facts, text in BAD]
        self.assertEqual(caught, [True] * 10 + [False] * 3)  # 后三句是已知漏洞，修好后要同步更新说明

    def test_unknown_skill_is_blocked(self):
        self.assertTrue(verify(RESUME, dict(GOOD, skills=["Kubernetes"])))


class ShapeTest(unittest.TestCase):
    def test_wrong_types_are_rejected(self):
        check_shape(GOOD)
        for change in (dict(summary=1), dict(skills="Python"), dict(skills=[["Python"]]), dict(gaps=[1]), dict(bullets=[]),
                       dict(bullets=[dict(facts=[["A1"]], text="x")]), dict(bullets=[dict(facts=["A1"], text=None)])):
            with self.assertRaises((KeyError, ValueError, TypeError), msg=str(change)):
                check_shape(dict(GOOD, **change))


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_job_requirement_must_be_quoted(self):
        with self.assertRaises(ValueError):
            read_job(FakeClient(dict(title="x", requirements=[dict(quote="编出来的要求")] * 3)), JOB)

    def test_never_renders_when_check_keeps_failing(self):
        client = FakeClient(REQS, MATCH, WRONG, WRONG, WRONG)
        r = run(client, RESUME, JOB, self.dir.name)
        self.assertIsNone(r["pdf"])
        self.assertIn("40", client.prompts[-1])  # 重写时带着上次的问题
        self.assertFalse((Path(self.dir.name) / "resume.pdf").exists())

    @unittest.skipUnless(shutil.which("xelatex"), "需要 xelatex")
    def test_resume_after_interruption(self):
        with self.assertRaises(RuntimeError):
            run(FakeClient(REQS, MATCH, RuntimeError("断线")), RESUME, JOB, self.dir.name)
        client = FakeClient(GOOD)
        r = run(client, RESUME, JOB, self.dir.name)
        self.assertEqual((client.asked, r["pages"]), (1, 1))  # 前两步没有重跑

    @unittest.skipUnless(shutil.which("xelatex"), "需要 xelatex")
    def test_failed_rerun_does_not_leave_old_pdf(self):
        pdf = Path(self.dir.name) / "resume.pdf"
        run(FakeClient(REQS, MATCH, GOOD), RESUME, JOB, self.dir.name)
        self.assertTrue(pdf.exists())
        run(FakeClient(REQS, MATCH, WRONG, WRONG, WRONG), RESUME, JOB + "\n补充说明", self.dir.name)
        self.assertFalse(pdf.exists())

    def test_changed_job_discards_old_progress(self):
        with self.assertRaises(RuntimeError):
            run(FakeClient(REQS, RuntimeError("断线")), RESUME, JOB, self.dir.name)
        client = FakeClient(REQS, MATCH, WRONG, WRONG, WRONG)
        run(client, RESUME, JOB + "\n补充说明", self.dir.name)
        self.assertEqual(client.asked, 5)


class RenderTest(unittest.TestCase):
    def test_special_characters_are_escaped(self):
        self.assertEqual(tex(r"50% & \input{x}"), r"50\% \& \textbackslash{}input\{x\}")

    @unittest.skipUnless(shutil.which("xelatex"), "需要 xelatex")
    def test_two_page_resume_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError, "2 页"):
                compile_pdf(fill(RESUME, "工程师", dict(GOOD, summary="很长的概述。" * 500)), d)
            self.assertTrue((Path(d) / "resume.log").exists())
            self.assertFalse((Path(d) / "resume.pdf").exists())


class ReplayTest(unittest.TestCase):
    def test_saved_answer_is_checked_again(self):
        def strict(o):
            if "reason" not in o:
                raise ValueError("缺说明")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "r.jsonl"
            replies = [dict(output={"a": 1}, attempts=1), dict(output={"a": 1, "reason": "x"}, attempts=1)]
            with mock.patch.object(Client, "_call", side_effect=replies):
                Client(path, live=True).ask("强", "s", "p", lambda o: None)
                with self.assertRaises(KeyError):
                    Client(path).ask("强", "s", "p", strict)
                Client(path, live=True).ask("强", "s", "p", strict)
            Client(path).ask("强", "s", "p", strict)  # 新回答覆盖旧记录

    def test_missing_record_never_invents_an_answer(self):
        with self.assertRaises(KeyError):
            Client("不存在.jsonl").ask("强", "s", "p", lambda o: None)

    def test_saved_records_match_published_comparison(self):
        rows = json.loads((ROOT / "data/compare.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 36)
        for r in rows:
            self.assertEqual(verify(RESUME, r["draft"]), r["problems"])


if __name__ == "__main__":
    unittest.main()
