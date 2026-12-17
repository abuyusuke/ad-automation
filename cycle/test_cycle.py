import unittest
from review_cycle import ACTIONS, HERE, read, report, exceptions, summary


class CycleTests(unittest.TestCase):
    def setUp(self):
        self.d = read()
        self.day = self.d["days"][-1]

    def test_totals(self):
        result = report(self.d)
        for text in (
            "280,000円|56件|5,000円",
            "950,000円|200件|4,750円",
            "2,810,000円|610件|4,607円",
        ):
            self.assertIn(text, result)

    def test_daily_holds(self):
        for status in [*ACTIONS, "不明"]:
            self.day["status"] = status
            out = report(self.d)
            self.assertIn("保留", out)
            self.assertNotIn("月計", out)
            self.assertNotIn("1万円を移す", out)

    def test_missing(self):
        self.day["social"] = None
        self.assertIn("未取得", report(self.d))

    def test_duplicate(self):
        self.day["date"] = "2026-09-22"
        self.assertIn("重複", report(self.d))

    def test_restatement(self):
        self.day["social"][1] += 1
        self.assertIn("週次入力と不一致", report(self.d))

    def test_brand(self):
        self.assertIn("CPA差だけで削らず", report(self.d))
        self.d["brand_subset"] = [35000, 36]
        self.assertIn("判断保留", report(self.d))

    def test_page(self):
        self.d["page_confirms_saturday"] = False
        self.assertIn("広告文案は保留", report(self.d))
        self.assertNotIn("土曜日に受け取れる", report(self.d))

    def test_approval(self):
        self.d["approved"] = False
        self.assertNotIn("承認後の週", report(self.d))

    def test_month(self):
        self.d["september_closed"] = False
        self.assertNotIn("月計", report(self.d))
        self.assertNotIn("2,810,000円", report(self.d))

    def test_quarter(self):
        self.d["august"] = None
        self.assertIn("月計", report(self.d))
        self.assertIn("四半期の評価を保留", report(self.d))

    def test_zero(self):
        self.assertIn("算出不可", summary([2000, 0]))

    def test_examples(self):
        for name, output in [("result", report(self.d)), ("exceptions", exceptions())]:
            self.assertEqual(
                output + "\n", (HERE / (name + ".md")).read_text(encoding="utf-8")
            )


if __name__ == "__main__":
    unittest.main()
