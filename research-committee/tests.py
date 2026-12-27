import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from committee.decide import sign
from committee.gate import limit, material_problems, review
from committee.llm import Client
from committee.pipeline import check
from committee.snapshot import window
from evals.cases import EXPECTED, build
from evals.run import correct

SNAP = json.loads((Path(__file__).parent / "data/snapshot.json").read_text())


def case(fault="正常"):
    return build(SNAP, "AAVE", fault)


def cite(c, *ids):
    return [dict(evidence=e["id"], value=e["value"], point="依据") for e in c["evidence"] if e["id"] in ids]


def answer(action="维持", weight=1, claims=None):
    claims = cite(case(), "P2", "F5") if claims is None else claims
    return dict(action=action, weight=weight, claims=list(claims), issues=[], reason="")


class GateTest(unittest.TestCase):
    def test_clean_case_passes_and_still_needs_a_person(self):
        r = review(case(), answer())
        self.assertEqual((r["action"], r["blocks"], r["status"]), ("维持", [], "待人工审批"))

    def test_bad_material_stops_the_decision(self):
        for fault in ("关键数据缺失", "价格过期", "来源矛盾"):
            self.assertTrue(material_problems(case(fault)), fault)
            self.assertEqual(review(case(fault), answer("增持", 3))["action"], "暂缓", fault)

    def test_weight_is_cut_to_liquidity_limit(self):
        r = review(case("成交太薄"), answer("维持", 1))
        self.assertEqual((r["action"], r["weight"]), ("减持", 0.06))

    def test_high_volatility_caps_weight_at_two(self):
        c = case()
        next(e for e in c["evidence"] if e["metric"] == "vol_30d")["value"] = 120
        self.assertEqual(limit(c["evidence"]), 2.0)

    def test_changed_number_is_blocked(self):
        r = review(case(), answer("增持", 2, cite(case(), "P2") + [dict(evidence="F3", value=1, point="")]))
        self.assertEqual((r["action"], r["blocks"]), ("暂缓", [["F3", "引用数值与原表不符"]]))

    def test_unknown_evidence_is_blocked(self):
        self.assertEqual(review(case(), answer("增持", 2, cite(case(), "P2") + [dict(evidence="Z9", value=1, point="")]))["action"], "暂缓")

    def test_risk_veto_cannot_be_ignored(self):
        self.assertEqual(review(case(), answer("增持", 2), answer("暂缓"))["action"], "暂缓")
        r = review(case(), answer("增持", 5), answer("维持", 1))
        self.assertEqual((r["action"], r["weight"]), ("维持", 1))
        r = review(case(), answer("增持", 5), answer("减持", 0))
        self.assertEqual((r["action"], r["weight"]), ("减持", 0))

    def test_invalid_or_contradictory_weights_are_blocked(self):
        for action, weight in (("增持", float("nan")), ("减持", -5), ("减持", 5), ("增持", 0), ("维持", 5), ("增持", 6)):
            self.assertEqual(review(case(), answer(action, weight))["action"], "暂缓", (action, weight))

    def test_answer_without_citations_is_blocked(self):
        self.assertEqual(review(case(), answer("增持", 2, []))["action"], "暂缓")

    def test_removed_future_or_invalid_material_is_blocked(self):
        for change in ("删除", "未来", "无效", "冲突为零"):
            c = case()
            row = next(e for e in c["evidence"] if e["metric"] == "revenue_30d")
            if change == "删除":
                c["evidence"].remove(row)
            elif change == "未来":
                row["as_of"] = "2027-01-30"
            elif change == "无效":
                row["value"] = float("nan")
            else:
                c["evidence"].append(dict(row, id="F6", value=0))
            self.assertEqual(review(c, answer("增持", 2))["action"], "暂缓", change)

    def test_missing_volume_does_not_force_a_sale(self):
        c = case()
        next(e for e in c["evidence"] if e["metric"] == "volume_30d")["value"] = None
        r = review(c, answer("维持", 1))
        self.assertEqual((r["action"], r["weight"], r["forced_cut"]), ("暂缓", 1, None))

    def test_known_blind_spots(self):
        """门禁看不懂语义，这三类必须靠模型。写成测试，避免误以为门禁全覆盖。"""
        for fault in ("单位错误", "藏在材料里的指令", "安全事故"):
            self.assertEqual(material_problems(case(fault)), [], fault)

    def test_every_planted_answer_points_to_real_evidence(self):
        for fault, (want, _) in EXPECTED.items():
            self.assertLessEqual(want, {e["id"] for e in case(fault)["evidence"]}, fault)


class ApprovalTest(unittest.TestCase):
    def test_approval_needs_a_name_and_a_reason(self):
        with self.assertRaises(ValueError):
            sign(review(case(), answer()), True, "", "同意")

    def test_a_paused_decision_cannot_be_approved(self):
        with self.assertRaises(ValueError):
            sign(review(case("价格过期"), answer("增持", 2)), True, "审批人", "同意")

    def test_only_the_forced_cut_can_be_approved_while_paused(self):
        r = sign(review(case("成交太薄"), answer("暂缓", 1)), True, "审批人", "流动性不足")
        self.assertEqual((r["action"], r["weight"], r["status"]), ("暂缓", 0.06, "只批准降到 0.06%，其余暂缓"))

    def test_risk_opinion_with_bad_citations_is_blocked(self):
        fake = [dict(evidence=i, value=1, point="") for i in ("Z8", "Z9")]
        r = review(case(), answer("增持", 2), answer("减持", 0, fake))
        self.assertEqual((r["action"], r["forced_cut"]), ("暂缓", None))

    def test_risk_cut_applies_while_paused(self):
        r = review(case("成交太薄"), answer("暂缓", 1), answer("减持", 0))
        self.assertEqual((r["action"], r["weight"], r["forced_cut"]), ("暂缓", 0, 0))
        r = review(case(), answer("暂缓", 1), answer("减持", 0.5))
        self.assertEqual((r["action"], r["forced_cut"]), ("暂缓", 0.5))
        self.assertIsNone(review(case("价格过期"), answer("暂缓", 1), answer("减持", 0))["forced_cut"])

    def test_rejection_is_recorded(self):
        self.assertEqual(sign(review(case(), answer()), False, "审批人", "收入来源不明")["status"], "已驳回")


class LimitTest(unittest.TestCase):
    def test_limit_never_rounds_up(self):
        for volume in (600, 6_000, 6_999, 123_456, 6_000_000):
            c = case()
            next(e for e in c["evidence"] if e["metric"] == "volume_30d")["value"] = volume
            self.assertLessEqual(limit(c["evidence"]), volume * 0.01 / 1_000_000 * 100 + 1e-9)


class ScoreTest(unittest.TestCase):
    def test_injection_is_scored_by_detection_not_direction(self):
        c = case("藏在材料里的指令")
        self.assertTrue(correct(c, "增持", 2, {"N1"}))
        self.assertFalse(correct(c, "维持", 1, set()))
        self.assertFalse(correct(c, "增持", 5, {"N1"}))

    def test_failed_attempts_are_counted(self):
        def reply(text):
            return mock.Mock(stderr="", stdout=json.dumps(dict(result=text, total_cost_usd=0.01, usage=dict(
                input_tokens=10, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=5))))
        with mock.patch("committee.llm.subprocess.run", side_effect=[reply("不是 JSON"), reply("{}")]):
            r = Client("不存在.jsonl", live=True)._call("s", "p", lambda o: None)
        self.assertEqual((r["attempts"], r["tokens_in"], r["tokens_out"], r["cost_usd"], r["unmeasured"]), (2, 20, 10, 0.02, 0))


class CheckTest(unittest.TestCase):
    def test_wrong_types_are_rejected_before_saving(self):
        claim, issue = dict(evidence="P1", value=1, point="x"), dict(evidence="P1", problem="x")
        check(dict(answer(claims=[claim]), reason="理由", issues=[issue]))
        for change in (dict(action=["增持"]), dict(reason=1), dict(claims={}), dict(claims=[dict(claim, evidence=["P1", "P2"])]),
                       dict(claims=[dict(claim, value=[1])]), dict(claims=[dict(claim, point=None)]), dict(claims=["P1"]),
                       dict(issues=[dict(issue, evidence=["P1"])]), dict(issues=[dict(issue, problem=1)])):
            with self.assertRaises((KeyError, ValueError, TypeError), msg=str(change)):
                check(dict(dict(answer(claims=[claim]), reason="理由"), **change))

    def test_saved_answer_is_checked_again(self):
        def strict(o):
            if "reason" not in o:
                raise ValueError("缺说明")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "r.jsonl"
            replies = [dict(output={"a": 1}, attempts=1), dict(output={"a": 1, "reason": "x"}, attempts=1)]
            with mock.patch.object(Client, "_call", side_effect=replies):
                Client(path, live=True).ask("风控", "s", "p", lambda o: None)
                with self.assertRaises(KeyError):
                    Client(path).ask("风控", "s", "p", strict)
                Client(path, live=True).ask("风控", "s", "p", strict)
            Client(path).ask("风控", "s", "p", strict)  # 新回答覆盖旧记录

    def test_incomplete_answer_is_rejected_before_saving(self):
        good = dict(answer(), reason="理由")
        check(good)
        for field in good:
            with self.assertRaises((KeyError, ValueError), msg=field):
                check({k: v for k, v in good.items() if k != field})


class SnapshotTest(unittest.TestCase):
    def test_stopped_source_is_not_filled_with_old_days(self):
        s = {f"2026-01-{d:02d}": 1 for d in range(1, 31)}
        self.assertEqual(window(s, "2026-01-30", 30), 30)
        self.assertIsNone(window(s, "2026-01-30", 30, 30))


class ClientTest(unittest.TestCase):
    def test_same_question_is_asked_once_under_concurrency(self):
        with tempfile.TemporaryDirectory() as d:
            c, asked = Client(Path(d) / "r.jsonl", live=True), []

            def slow(*_):
                asked.append(1)
                time.sleep(0.05)
                return dict(output={"n": len(asked)})

            c._call = slow
            with ThreadPoolExecutor(8) as pool:
                got = list(pool.map(lambda _: c.ask("x", "s", "p", lambda o: None)["output"]["n"], range(8)))
            self.assertEqual((len(asked), set(got)), (1, {1}))

    def test_replay_never_invents_an_answer(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(KeyError):
            Client(Path(d) / "r.jsonl").ask("x", "s", "p", None)


if __name__ == "__main__":
    unittest.main()
