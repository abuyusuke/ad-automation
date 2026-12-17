"""月中、月初、月末での費用と配分の検算。"""
from copy import deepcopy
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
import unittest

from test_margins import authorize
from review import forecast, midmonth, report, sample


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.d = midmonth()
        self.rows = self.d["campaigns"]
        self.first = self.rows[0]

    def hold(self, reason):
        s = report(self.d)
        self.assertIn(reason, s)
        self.assertIn("保留", s)
        self.assertNotIn("試す案", s)

    def test_month_and_week_are_different(self):
        s = report(self.d)
        for value in (
            "実績 930,000円",
            "残り13日の予測 716,000円",
            "1,646,000円",
            "385,000円 ÷ 77件",
            "|385,000円|331,000円|",
            "翌日から7日間",
        ):
            self.assertIn(value, s)

    def test_every_option_preserves_total(self):
        lines = [x for x in report(self.d).splitlines() if x.endswith("|1,646,000円|")]
        self.assertEqual(len(lines), 3)
        for line, n in zip(lines, [77, 78, 79]):
            cells = line.strip("|").split("|")
            amounts = [int(x[:-1].replace(",", "")) for x in cells[1:4]]
            self.assertEqual(sum(amounts), 385000)
            self.assertEqual(amounts[2], 105000)
            self.assertEqual(cells[4], f"{n}.0件")
            self.assertEqual(cells[5], f"{round(385000/n):,}円")

    def test_weekday_average_without_rounding(self):
        h = self.first["history"]
        h["2026-09-04"] += 1
        h["2026-09-05"] -= 1
        future, _ = forecast(self.first, date(2026, 9, 17), 13)
        self.assertEqual(future[:3], [Fraction(36001, 2), Fraction(49999, 2), 25000])
        self.assertEqual(sum(future), 262000)

    def test_fraction_over_budget(self):
        self.d["budget"] = 1646000
        h = self.first["history"]
        h["2026-09-04"] += 1
        h["2026-09-10"] -= 1
        s = report(self.d)
        self.assertIn("超過）", s)
        self.assertNotIn("試す案", s)

    def test_missing_date(self):
        del self.first["history"]["2026-09-07"]
        self.hold("履歴不足")

    def test_missing_value(self):
        self.first["history"]["2026-09-07"] = None
        self.hold("日別費用")

    def test_missing_third_campaign_order(self):
        self.rows[2]["now"]["orders"] = None
        self.hold("購入数が未取得")
        self.assertIn("1,646,000円", report(self.d))

    def test_week_disagrees_with_daily(self):
        self.first["now"]["cost"] += 1
        self.hold("日別と週別")

    def test_conflicting_inputs(self):
        self.first["remaining"] = [0] * 13
        self.hold("予測方式")

    def test_cap(self):
        self.d["budget"] = 1645999
        s = report(self.d)
        self.assertIn("上限超過分は 1円", s)
        self.assertNotIn("試す案", s)
        self.d["budget"] = 1646000
        authorize(self.d)
        self.assertIn("試す案", report(self.d))

    def test_over_spent(self):
        self.d["budget"] = 925000
        s = report(self.d)
        self.assertIn("実績だけで上限を超過", s)
        self.assertNotIn("試す案", s)

    def test_four_campaigns(self):
        extra = deepcopy(self.rows[2])
        extra["name"] = "検索・季節便"
        self.rows.append(extra)
        self.d["budget"] = 2150000
        s = report(self.d)
        self.assertIn("490,000円 ÷ 98件", s)
        self.assertIn(
            "|150,000円|130,000円|105,000円|105,000円|99.0件|4,949円|2,052,000円|", s
        )

    def test_month_crossing(self):
        self.d.update(as_of="2026-10-03", spent_before_weeks=0)
        for r in self.rows:
            r["history"] = {
                str(date.fromisoformat(k) + timedelta(days=16)): v
                for k, v in r["history"].items()
            }
        self.assertIn("実績 162,000円", report(self.d))
        self.d["spent_before_weeks"] = 1
        self.hold("当月実績の重複")

    def test_short_period(self):
        d = sample()
        d.update(as_of="2026-09-27", spent_before_weeks=270000)
        for r in d["campaigns"]:
            r["remaining"] = [20000] * 3
        s = report(d)
        self.assertIn("残り3日間の配分案", s)
        self.assertIn("|70,000円|50,000円|25.0件|4,800円|950,000円|", s)

    def test_closed_month(self):
        self.d = sample()
        self.d.update(as_of="2026-09-30", spent_before_weeks=390000)
        for r in self.d["campaigns"]:
            r["remaining"] = []
        self.hold("月末のため")

    def test_published_file(self):
        self.assertEqual(
            report(self.d) + "\n",
            Path(__file__).with_name("midmonth.md").read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
