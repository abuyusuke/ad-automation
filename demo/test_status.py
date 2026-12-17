import unittest
import json
from pathlib import Path
from report import report


class DailyStatus(unittest.TestCase):
    def test_four(self):
        row = json.loads(Path(__file__).with_name("sample.json").read_text())[0]
        row["metrics"]["conversions"] = 4
        for status, label in [(True, "確定済み"), (False, "未確定"), (None, "確定状況不明")]:
            text = report([dict(row, confirmed=status)])
            for word in (label, "当日4件", "少数", "原因は断定せず"):
                self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
