import unittest
from review import midmonth, report, sample


class WeeklyChart(unittest.TestCase):
    def test_published_example(self):
        d = sample()
        self.assertEqual(d["as_of"], "2026-09-23")
        for period, expected in (("before", [35, 28]), ("now", [35, 21])):
            values = [row[period] for row in d["campaigns"]]
            self.assertEqual([v["orders"] for v in values], expected)
            self.assertEqual([v["cost"] for v in values], [140000, 140000])
        self.assertIn("../reports/week.svg", report(d))

    def test_other_inputs_do_not_show_sample(self):
        d = sample()
        d["campaigns"][1]["now"]["orders"] = 22
        self.assertNotIn("week.svg", report(d))
        self.assertNotIn("week.svg", report(midmonth()))
        d = sample()
        d["campaigns"][1]["pending"] = True
        self.assertNotIn("week.svg", report(d))
