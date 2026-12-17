import unittest
from test_margins import authorize
from review import sample, midmonth, report, marginal


class Conditions(unittest.TestCase):
    def setUp(self):
        self.d = sample()
        self.r = self.d["campaigns"][1]

    def held(self, reason):
        s = report(self.d)
        self.assertIn(reason, s)
        self.assertIn("保留", s)
        self.assertNotIn("試す案", s)

    def test_brand(self):
        authorize(self.d)
        self.assertIn("試す案", report(self.d))
        self.r["segment"] = "指名"
        self.held("競合と表示シェア")
        self.r["segment"] = "一般"
        self.r["name"] = "Google 検索・指名"
        self.held("競合と表示シェア")
        self.d["spent_before_weeks"] = 210000
        self.assertIn("指名保護", report(self.d))
        self.assertNotIn("縮小・停止を検討", report(self.d))

    def test_missing_segment(self):
        del self.r["segment"]
        self.held("指名区分")

    def test_floor(self):
        self.d["minimum_spend"] = 990000
        self.held("40,000円不足")
        self.assertIn("追加CPA", report(self.d))
        self.d["minimum_spend"] = None
        self.held("消化下限")
        for floor in (0, 950000):
            self.d["minimum_spend"] = floor
            authorize(self.d)
            self.assertIn("試す案", report(self.d))

    def test_target(self):
        for status in ("仮", None):
            self.d["target_status"] = status
            self.held("利益")
        del self.d["target_cpa"]
        self.held("未設定")

    def test_require_every_field(self):
        for k in sample()["review_plan"]:
            with self.subTest(field=k):
                self.d = sample()
                del self.d["review_plan"][k]
                self.held("確認")

    def test_review_dates(self):
        out = report(self.d)
        for word in ("2026-09-24", "2026-10-01", "予算責任者", "確定週の5,000円", "復元", "逆方向"):
            self.assertIn(word, out)

    def test_lag(self):
        self.d.update(as_of="2026-08-18", lag_days=7)
        for row in self.d["campaigns"]:
            row["remaining"] = [10000] * 12 + [20000]
            row["pending"] = True
        self.held("履歴不足")
        for row in self.d["campaigns"]:
            row["closed_weeks"] = {
                "2026-08-11": dict(row["now"], confirmed=True),
                "2026-08-04": dict(row["before"], confirmed=True),
            }
        self.r["now"]["orders"] = 100
        s = report(self.d)
        self.assertIn("2026-08-05 〜 2026-08-11", s)
        self.assertIn("判定週CPA 5,000円", s)
        self.assertIn("参考のみ", s)
        self.r["closed_weeks"]["2026-08-04"]["confirmed"] = False
        self.held("履歴不足")

    def test_marginal(self):
        for amount, n in [(10000, 2), (10000, 0), (None, 1)]:
            self.assertIn("増額を保留", marginal(amount, n, 4500))
        self.assertIn("目標以内", marginal(9000, 2, 4500))

    def test_labels(self):
        for d in (sample(), midmonth()):
            for tag in ("【仮値】", "【実績】", "【見込み】", "【未確認】"):
                self.assertIn(tag, report(d))
            d["campaigns"][0]["pending"] = True
            self.assertIn("【未確認】**施策判断を保留", report(d))


if __name__ == "__main__":
    unittest.main()
