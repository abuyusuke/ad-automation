import unittest
from pathlib import Path
from check import decide, partial, report, snapshot


class Checks(unittest.TestCase):
    def setUp(self):
        self.p, self.now, self.used, self.log, self.restore = partial()

    def test_preflight(self):
        current = snapshot(self.p)
        self.assertIn("事前照合一致", decide(self.p, current, set()))
        self.assertIn("停止", decide(self.p, current, self.used))
        current["search-A"]["revision"] = "s3"
        self.assertIn("停止", decide(self.p, current, set()))

    def test_bad_approval(self):
        for key in ("before", "delta", "revision"):
            p = partial()[0]
            del p["targets"]["search-A"][key]
            self.assertIn("停止", decide(p, self.now, set()))

    def test_partial(self):
        self.assertIn("別途承認", decide(self.p, self.now, self.used, self.log))
        self.assertIn("search-A のみ", decide(*partial()))
        self.restore["to"] = 150000
        self.assertNotIn(
            "復旧候補", decide(self.p, self.now, self.used, self.log, self.restore)
        )

    def test_race(self):
        for key in self.now:
            for field in ("amount", "revision"):
                args = partial()
                args[1][key][field] = "other"
                self.assertIn("停止", decide(*args))

    def test_unknown(self):
        for field in ("id", "run", "status", "observed"):
            args = partial()
            del args[3]["social-B"][field]
            self.assertIn("停止", decide(*args))
        self.log["social-B"]["status"] = "unknown"
        self.assertIn("停止", decide(self.p, self.now, self.used, self.log))

    def test_success(self):
        after = {"amount": 130000, "revision": "m2"}
        self.log["social-B"].update(status="success", observed=after)
        self.now["social-B"] = after
        self.assertIn("再送不要", decide(self.p, self.now, self.used, self.log))

    def test_output(self):
        self.assertEqual(
            report() + "\n",
            Path(__file__).with_name("result.md").read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
