import unittest
from pathlib import Path
import features as f
import measurement as m


class Features(unittest.TestCase):
    def test_states(self):
        for update, expected in [
            ({}, "未設定"),
            ({"enabled": True}, "導入済み"),
            ({"available": None}, "未確認"),
            ({"deferred": True}, "意図的な見送り"),
            ({"age_days": 59}, "対象外"),
        ]:
            row = {**f.sample()["search"], **update}
            state, advice = f.advice(row)
            self.assertEqual(expected, state)
            self.assertEqual("試す候補" in advice, state == "未設定")

    def test_requirements(self):
        row = f.sample()["search"]
        for field in (
            "policy_history_ok",
            "active_campaign",
            "text_ads_running",
            "eligible_category",
            "available",
        ):
            self.assertEqual("対象外", f.search_state(dict(row, **{field: False})))
            self.assertEqual("未確認", f.search_state(dict(row, **{field: None})))
        self.assertEqual("未設定", f.search_state(dict(row, age_days=60)))
        self.assertEqual("対象外", f.search_state(dict(row, search_cost_30_days=0)))

    def test_photo_and_deferral(self):
        self.assertIn(
            "保留", f.advice(dict(f.sample()["search"], approved_photos=None))[1]
        )
        self.assertIn("再提案", f.advice(dict(f.sample()["search"], deferred=True))[1])

    def test_version(self):
        self.assertIn("並行照合", f.report(f.sample()))
        self.assertIn("直接対象外", f.report(dict(f.sample(), api_major=24)))
        self.assertIn("影響判定を保留", f.report({}))

    def test_meta(self):
        self.assertIn("提供と設定を確認するまで保留", f.report(f.sample()))
        self.assertIn(
            "制作方針変更時",
            f.report(
                dict(
                    f.sample(),
                    meta_image_available=True,
                    meta_image_enabled=False,
                    meta_deferred=True,
                )
            ),
        )


class Measurement(unittest.TestCase):
    def test_normal(self):
        s = m.report(m.sample())
        for x in ("差は1件", "75.0%", "16.0%", "申込ボタン"):
            self.assertIn(x, s)

    def test_credit_window(self):
        for key in ("date_basis", "credit_window"):
            rows = m.sample()
            rows[1][key] = "unknown"
            self.assertIn("判定保留", m.report(rows))

    def test_boundaries(self):
        for n, ok in [("33", True), ("32", False), ("38", False), ("0", False)]:
            rows = m.sample()
            rows[1]["purchases"] = n
            self.assertEqual("申込ボタン" in m.report(rows), ok)

    def test_not_comparable(self):
        for key, value in [
            ("start", "2026-09-18"),
            ("end", "2026-09-24"),
            ("definition", "all"),
            ("unit", "event"),
            ("closed", "no"),
            ("scope", "all"),
            ("timezone", "UTC"),
            ("purchases", ""),
        ]:
            rows = m.sample()
            rows[1][key] = value
            self.assertIn("保留", m.report(rows))
            self.assertNotIn("申込ボタン", m.report(rows))

    def test_clarity_scope(self):
        for key, value in [
            ("definition", "home"),
            ("unit", "click"),
            ("closed", "no"),
            ("detail_visits", "0"),
            ("dead_click_visits", "301"),
        ]:
            rows = m.sample()
            rows[2][key] = value
            self.assertIn("保留", m.report(rows))

    def test_missing_and_duplicate(self):
        rows = m.sample()
        self.assertIn("保留", m.report(rows[:2]))
        self.assertIn("保留", m.report(rows + rows[:1]))

    def test_route(self):
        rows = m.sample()
        rows[1].update(details="300", checkout="150")
        self.assertIn("同じなので", m.report(rows))
        rows[1]["checkout"] = "250"
        self.assertIn("入口ページ", m.report(rows))
        rows[1]["checkout"] = "301"
        self.assertIn("保留", m.report(rows))

    def test_files(self):
        for name, output in [
            ("measurement", m.examples()),
            ("features", f.report(f.sample())),
        ]:
            self.assertEqual(
                Path(__file__).with_name(name + ".md").read_text(encoding="utf-8"),
                output + "\n",
            )


if __name__ == "__main__":
    unittest.main()
