"""Regression checks for the dialogue pilot. No lines or scene keys in failures."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TABLE = "Dialogs.csv"
# J001 starts here in the source index, counting from one without the header.
FIRST = 20159
COUNT = 154
# Bind each approved text to its position even when the file manifest is regenerated.
APPROVED_TEXT = {
    25: "bee00bbdfceb97e637b3e4b17297f616315dc63fcbb4e473051d4484a84c287a",
    29: "ad1539ecec8ee9b1baacd99204dee32dad42f14be82efdf57bc106aca56b1697",
    52: "b449ae145b1690b3597794c078b4ebe34dc1fb195c2b892a6c87b414d150d972",
    89: "f1c1dc94aa8b2a98ff600afd7bfad61dadb99fd688a61bb4a6601b4622a6fa22",
}


class TestStageSix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixes = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())[TABLE]
        index = json.loads((ROOT / "translation/keys.json").read_bytes())[TABLE]
        cls.keys = [item[0] for item in index[FIRST - 1:FIRST - 1 + COUNT]]
        with (ROOT / "translation/Russian" / TABLE).open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream)
            next(rows)
            cls.rows = [row for i, row in enumerate(rows, 1) if FIRST <= i < FIRST + COUNT]

    def approved(self, number):
        key = self.keys[number - 1]
        row = self.rows[number - 1]
        self.assertTrue(row[0] == key and row[-1] and self.fixes.get(key) == row[-1])
        self.assertEqual(hashlib.sha256(row[-1].encode()).hexdigest(), APPROVED_TEXT[number])
        return row[-1]

    def test_pilot_identity_and_roles(self):
        # Pin the order, area, speakers and line types independently of the Russian wording.
        self.assertEqual(len(self.rows), COUNT)
        self.assertTrue([r[0] for r in self.rows] == self.keys)
        fields = json.dumps([r[:-1] for r in self.rows], ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(hashlib.sha256(fields.encode()).hexdigest(), "4bc15a2a4b000e23614fc6749b82053047b10f177c2a1cd40f73a593cf489cd3")
        self.assertEqual(sum(r[3] == "CHOICE" for r in self.rows), 39)
        self.assertTrue(all(r[-1].strip() for r in self.rows))

    def test_standalone_speech_follows_project_punctuation(self):
        for number in (25, 29, 52):
            with self.subTest(number=number):
                text = self.approved(number)
                self.assertTrue(text.startswith("«") and text.endswith(".»"))
                self.assertEqual((text.count("«"), text.count("»")), (1, 1))
                self.assertTrue(self.rows[number - 1][3] == "LINE")

    def test_action_keeps_infinitive_and_parentheses(self):
        text = self.approved(89)
        self.assertTrue(self.rows[88][3] == "CHOICE")
        self.assertTrue(text.startswith("(Просто смотреть ") and text.endswith(".)"))
        self.assertTrue("«" not in text and "»" not in text)

    def test_repeated_alternatives_stay_distinct(self):
        # Identical strings still have individual keys and can belong to different turns.
        for group in ((4, 5), (11, 46), (67, 74, 80), (117, 121, 123)):
            with self.subTest(group=group):
                cells = [self.rows[i - 1] for i in group]
                self.assertEqual(len({r[0] for r in cells}), len(group))
                self.assertEqual(len({r[-1] for r in cells}), 1)
