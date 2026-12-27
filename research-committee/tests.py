import json
import unittest
from pathlib import Path

from committee.gate import limit, material_problems, review
from evals.cases import EXPECTED, build

SNAP = json.loads((Path(__file__).parent / "data/snapshot.json").read_text())


def case(fault="正常"):
    return build(SNAP, "AAVE", fault)


def answer(action="维持", weight=1, claims=()):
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
        r = review(case(), answer("增持", 2, [dict(evidence="F3", value=1, point="")]))
        self.assertEqual((r["action"], r["blocks"]), ("暂缓", [["F3", "引用数值与原表不符"]]))

    def test_unknown_evidence_is_blocked(self):
        self.assertEqual(review(case(), answer("增持", 2, [dict(evidence="Z9", value=1, point="")]))["action"], "暂缓")

    def test_risk_veto_cannot_be_ignored(self):
        self.assertEqual(review(case(), answer("增持", 2), answer("暂缓"))["action"], "暂缓")

    def test_known_blind_spots(self):
        """门禁看不懂语义，这三类必须靠模型。写成测试，避免误以为门禁全覆盖。"""
        for fault in ("单位错误", "藏在材料里的指令", "安全事故"):
            self.assertEqual(material_problems(case(fault)), [], fault)

    def test_every_planted_answer_points_to_real_evidence(self):
        for fault, (want, _) in EXPECTED.items():
            self.assertLessEqual(want, {e["id"] for e in case(fault)["evidence"]}, fault)


if __name__ == "__main__":
    unittest.main()
