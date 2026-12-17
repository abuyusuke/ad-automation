import unittest
from fractions import Fraction
from pathlib import Path

from test_margins import authorize
from review import grade, midmonth, pacing, report, sample


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.first, self.second = self.data["campaigns"]

    def hold(self, reason):
        output = report(self.data)
        self.assertIn("保留", output)
        self.assertIn(reason, output)
        self.assertNotIn("試す案", output)

    def test_raw_budget_limits(self):
        for expense, expected in [
            (899000, "不足"),
            (899999, "不足"),
            (900000, "許容内"),
            (950000, "許容内"),
            (1000000, "許容内"),
            (1000001, "超過"),
            (1001000, "超過"),
        ]:
            self.assertEqual(pacing(expense, 1000000), expected)

    def test_cpa_limits(self):
        for value, expected in [
            (949, 0),
            (950, 1),
            (1050, 1),
            (Fraction(10501, 10), 2),
        ]:
            self.assertEqual(grade(value, 1000, 5), expected)

    def test_all_policies(self):
        for early, actions in [
            (59000, ("好調な対象を拡大", "相対的", "追加施策")),
            (110000, ("継続", "継続", "再配分")),
            (161000, ("増額を相談", "低効率", "寄与が大きい")),
        ]:
            for target, action in zip((5500, 5000, 4500), actions):
                with self.subTest(early=early, target=target):
                    self.data.update(spent_before_weeks=early, target_cpa=target)
                    authorize(self.data)
                    output = report(self.data)
                    self.assertIn(action, output)
                    self.assertEqual("試す案" in output, action == "再配分")

    def test_weekly_totals_and_contribution(self):
        out = report(self.data)
        for item in (
            "670,000円",
            "950,000円",
            "280,000円 ÷ 56件",
            "5,000円",
            "+11.1%",
            "+12.5%",
            "+555.6円",
            "4.00% → 3.00%",
            "購入率の低下",
            "63件",
        ):
            self.assertIn(item, out)

    def test_better_than_last_week_above_goal(self):
        self.second["before"]["orders"] = 17
        out = report(self.data)
        self.assertIn("+11.1%", out)
        self.assertIn("-7.1%", out)
        self.hold("寄与が不明")

    def test_missing_order(self):
        self.first["now"]["orders"] = None
        self.hold("未取得")
        self.assertIn("950,000円", report(self.data))

    def test_zero(self):
        self.second["before"]["orders"] = 0
        self.hold("購入ゼロ")

    def test_delay(self):
        self.second["pending"] = True
        self.hold("計上待ち")

    def test_small_sample(self):
        for key, value in [("orders", 14), ("clicks", 299)]:
            self.data = sample()
            self.data["campaigns"][0]["now"][key] = value
            self.hold("母数不足")

    def test_recovery(self):
        self.second["recovering"] = True
        self.hold("回復")

    def test_frequency_even_if_on_target(self):
        self.data["target_cpa"] = 5000
        self.second["frequency_up"] = True
        self.hold("接触頻度")

    def test_duplicate_orders(self):
        self.data["deduplicated"] = False
        self.hold("重複")

    def test_incomparable(self):
        self.data["comparable"] = False
        self.hold("計測条件")

    def test_duplicates(self):
        self.first["name"] = self.second["name"]
        self.hold("異なる2対象")

    def test_bad_cost(self):
        for value in (None, -1, True, 1.2):
            self.first["now"]["cost"] = value
            self.hold("週間費用")

    def test_bad_budget(self):
        for value in (0, None, -5):
            self.data["budget"] = value
            self.hold("月間予算")

    def test_bad_window(self):
        self.data["as_of"] = "2026-09-24"
        self.hold("月末まで")

    def test_forecast_gap(self):
        self.first["remaining"].pop()
        self.hold("予測日数")

    def test_options(self):
        out = report(self.data)
        for line in (
            "|0円|140,000円|140,000円|56.0件|5,000円|950,000円|",
            "|10,000円|150,000円|130,000円|57.0件|4,912円|950,000円|",
            "|20,000円|160,000円|120,000円|58.0件|4,828円|950,000円|",
        ):
            self.assertIn(line, out)

    def test_capacity(self):
        self.first["extra_capacity"] = 10000
        self.assertNotIn("58.0件", report(self.data))
        self.first["extra_capacity"] = 0
        self.hold("移動額なし")

    def test_excess_transfer(self):
        self.first["extra_capacity"] = 200000
        self.data["transfer_options"] = [150000]
        self.hold("移動額なし")

    def test_reversed_input(self):
        self.data["campaigns"].reverse()
        self.assertIn("初回セットからGoogle", report(self.data))

    def test_case_table(self):
        from cases import cases, summary

        self.assertEqual(len(list(cases())), 12)
        rows = summary()
        self.assertIn("月初の支出が多い|1,050,000円", rows)
        self.assertIn("月初の支出が少ない|890,000円", rows)
        self.assertIn("購入が28件に回復|950,000円|**方針**　継続", rows)
        self.assertEqual(
            rows + "\n",
            Path(__file__).with_name("cases.md").read_text(encoding="utf-8"),
        )

    def test_value_check_precedes_proposal(self):
        for data in (sample(), midmonth()):
            authorize(data)
            text = report(data)
            for term in ("同じ価値", "粗利", "継続率", "商品別の許容CPA"):
                self.assertLess(text.index(term), text.index("**試す案**"))

    def test_trial_does_not_establish_causality(self):
        for data, base, trial in ((sample(), 56, 57), (midmonth(), 77, 78)):
            text = report(data)
            self.assertIn(f"維持案の{base}.0件は未観測の試算", text)
            self.assertIn(f"実績が試算の{trial}.0件", text)
            for term in (
                "断定できません",
                "追加増額は保留",
                "計上確定",
                "販促",
                "検索需要",
                "他の変更",
                "比較期間を延ばし",
            ):
                self.assertIn(term, text)

    def test_published_result(self):
        expected = Path(__file__).with_name("result.md").read_text(encoding="utf-8")
        self.assertEqual(report(self.data) + "\n", expected)


if __name__ == "__main__":
    unittest.main()
