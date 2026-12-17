import json
import unittest
from decimal import Decimal
from pathlib import Path

from report import cpa, normalize, report


class Demo(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads(Path(__file__).with_name("sample.json").read_text(encoding="utf-8"))

    def test_micro_units(self):
        self.assertEqual(normalize(self.rows[0]).cost, Decimal(6000))

    def test_missing_is_not_zero(self):
        self.assertEqual(normalize(self.rows[1]).purchases, 0)
        self.assertIsNone(normalize(self.rows[2]).purchases)

    def test_incomplete_total(self):
        output = report(self.rows)
        self.assertIn("全体CPAは保留", output)
        self.assertIn("総費用　18,000円", output)
        self.assertIn("費用 12,000円 ／ 購入 3件 ／ CPA 4,000円", output)

    def test_include_cost_of_zero_purchase_campaign(self):
        self.assertIn("全体（2件）　費用 12,000円 ／ 購入 3件 ／ CPA 4,000円",
                      report(self.rows[:2]))

    def test_fractional_conversion(self):
        self.assertEqual(cpa(Decimal(6000), Decimal("1.5")), "4,000円")

    def test_zero_denominator(self):
        self.assertEqual(cpa(Decimal(6000), Decimal(0)), "算出不可")

    def test_duplicate_purchase(self):
        self.rows[1]["actions"] *= 2
        with self.assertRaises(ValueError):
            report(self.rows)

    def test_mixed_dates(self):
        self.rows[1]["date_start"] = "2026-08-19"
        with self.assertRaises(ValueError):
            report(self.rows)

    def test_negative_cost(self):
        self.rows[1]["spend"] = "-1"
        with self.assertRaises(ValueError):
            report(self.rows)

    def test_all_missing(self):
        self.assertNotIn("4,000円", report(self.rows[2:]))
        self.assertIn("全体CPAは保留", report(self.rows[2:]))


if __name__ == "__main__":
    unittest.main()
