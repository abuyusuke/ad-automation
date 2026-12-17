import unittest
from review_cycle import exclusion, read, report, trial_status


class Decisions(unittest.TestCase):
    def test_exact(self):
        d = read()
        self.assertIn("完全一致 [食材宅配 求人]", exclusion(d))
        self.assertIn("重複なし", exclusion(d))
        d["negatives"] = ["[食材宅配  求人]"]
        self.assertIn("追加不要", exclusion(d))
        d["negatives"] = None
        self.assertIn("一覧なし", exclusion(d))

    def test_overblocking(self):
        for key, value in [
            ("active_keywords", ["食材宅配 求人"]),
            ("query_orders", 1),
            ("query_orders", None),
        ]:
            d = read()
            d[key] = value
            self.assertIn("保留", exclusion(d))

    def test_trial(self):
        text = trial_status([[12, 5], [16, 0]])
        for term in ("12〜17件", "未確定5件", "採否を決めず", "6万円", "10月12日", "元の広告文"):
            self.assertIn(term, text)

    def test_monthly(self):
        d = read()
        self.assertIn("合計 950,000円", report(d))
        d["early_costs"][0][0] += 1
        self.assertIn("金額差", report(d))
        self.assertNotIn("四半期|", report(d))


if __name__ == "__main__":
    unittest.main()
