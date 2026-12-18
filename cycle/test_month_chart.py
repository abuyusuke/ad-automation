import unittest
from unittest.mock import patch
from review_cycle import read, report


class MonthlyChart(unittest.TestCase):
    def test_edited_input_file(self):
        changed = read()
        changed["august"] = [960000, 199]

        def load(name="input.json"):
            return changed if name == "input.json" else read(name)

        with patch("review_cycle.read", side_effect=load) as current:
            output = report(current())
        self.assertIn("|8月|960,000円|199件|", output)
        self.assertNotIn("month.svg", output)
        self.assertNotIn("8月と購入数は同じ", output)

    def test_published_example(self):
        d = read()
        self.assertEqual(d["july"], [900000, 210])
        self.assertEqual(d["august"], [960000, 200])
        parts = [d["september_1_16"], d["september_24_30"]]
        parts.extend(day[key] for day in d["days"] for key in ("search", "social"))
        cost, orders = map(sum, zip(*parts))
        self.assertEqual((cost, orders, cost / orders), (950000, 200, 4750))
        self.assertEqual((cost + 4499) // 4500 - orders, 12)
        self.assertIn("../reports/month.svg", report(d))

    def test_other_inputs_do_not_show_sample(self):
        for field, value in (("august", [960000, 199]), ("september_closed", False),
                             ("prior_months_closed", False), ("approved", False)):
            d = read()
            d[field] = value
            self.assertNotIn("month.svg", report(d))
