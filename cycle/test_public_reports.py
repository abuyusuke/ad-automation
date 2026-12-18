"""公開した固定例の数値・ラベル・図の位置を入力データから再計算する。"""
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class ReportExamples(unittest.TestCase):
    def setUp(self):
        self.data = load("cycle/input.json")
        self.rows = load("weekly/example.json")["campaigns"]
        self.week = (REPORTS / "weekly.md").read_text(encoding="utf-8")
        self.month = (REPORTS / "monthly.md").read_text(encoding="utf-8")

    def test_weekly_bars_and_orders(self):
        chart = ElementTree.parse(REPORTS / "week.svg")
        bars = chart.findall(".//{*}rect[@x='223']")
        labels = chart.findall(".//{*}text[@x='550']") + chart.findall(".//{*}text[@x='487']") + chart.findall(".//{*}text[@x='424']")
        orders = [row[k]["orders"] for row in self.rows for k in ("before", "now")]
        self.assertEqual([int(x.get("width")) for x in bars], [9 * n for n in orders])
        self.assertEqual([x.text for x in labels], [f"{n}件" for n in orders])
        for row in self.rows:
            a, b = row["before"]["orders"], row["now"]["orders"]
            self.assertIn(f"| {a}件 | {b}件 |", self.week)

    def check_line(self, name, periods, origin, scale):
        chart = ElementTree.parse(REPORTS / name)
        labels = [x.text for x in chart.findall(".//{*}text")]
        points = chart.findall(".//{*}circle")
        self.assertEqual(len(points), len(periods))
        for point, (cost, count) in zip(points, periods):
            self.assertAlmostEqual(float(point.get("cy")), origin - scale * cost / count, delta=0.03)
            self.assertIn(f"{cost / count:,.0f}円", labels)

    def test_september_totals_and_trends(self):
        before, now = [[sum(row[k][field] for row in self.rows)
                        for field in ("cost", "orders")] for k in ("before", "now")]
        daily = [day[key] for day in self.data["days"] for key in ("search", "social")]
        self.assertEqual(now, list(map(sum, zip(*daily))))
        first = [x-y for x, y in zip(self.data["september_1_16"], before)]
        weeks = [before, now, self.data["september_24_30"]]
        total = list(map(sum, zip(first, *weeks)))
        for label, (cost, count) in zip(("1〜9", "10〜16", "17〜23", "24〜30"), [first, *weeks]):
            self.assertIn(f"| 9月{label}日 | {cost // 10000}万円 | {count}件 | {cost/count:,.0f}円 |", self.month)
        cost, count = total
        self.assertIn(f"| **9月合計** | **{cost // 10000}万円** | **{count}件** | **{cost/count:,.0f}円** |", self.month)
        self.check_line("september.svg", weeks, 258, 0.032)
        self.check_line("month.svg", [self.data["july"], self.data["august"], total], 502, 0.0384)
