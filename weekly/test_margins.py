import json
from pathlib import Path
import unittest
from review import sample, report


def authorize(d):
    d["pilot"] = json.loads(
        (Path(__file__).resolve().parents[1] / "cycle" / "input.json").read_text(
            encoding="utf-8"
        )
    )["pilot"]
    d["pilot"]["as_of"] = d["as_of"]


class Margins(unittest.TestCase):
    def test_adverse(self):
        d = sample()
        authorize(d)
        d.update(increase_cpa=5000, decrease_cpa=2500)
        s = report(d)
        self.assertIn("56.0 ＋ 2.0 − 4.0 ＝ 54.0件", s.split("【反例】")[0])
        self.assertIn("移動を見送ります", s)
        self.assertNotIn("試す案", s)

    def test_no_gain(self):
        d = sample()
        authorize(d)
        d.update(increase_cpa=4000, decrease_cpa=4000)
        self.assertNotIn("試す案", report(d))

    def test_unknown(self):
        d = sample()
        self.assertIn("基本方針は維持", report(d))
        self.assertNotIn("試す案", report(d))
        authorize(d)
        self.assertIn("試す案", report(d))
        for field in list(d["pilot"]):
            authorize(d)
            del d["pilot"][field]
            self.assertNotIn("試す案", report(d), field)

    def test_positive(self):
        d = sample()
        d.update(increase_cpa=4000, decrease_cpa=8000)
        self.assertNotIn("試す案", report(d))
        authorize(d)
        self.assertIn("試す案", report(d))
        d["pilot"]["amount"] = 20000
        self.assertNotIn("試す案", report(d))


if __name__ == "__main__":
    unittest.main()
