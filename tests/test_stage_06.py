"""Regression checks for the dialogue batches. No lines or scene keys in failures."""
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


class DialogueBatch:
    @classmethod
    def setUpClass(cls):
        cls.fixes = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())[TABLE]
        index = json.loads((ROOT / "translation/keys.json").read_bytes())[TABLE]
        cls.keys = [item[0] for item in index[cls.first - 1:cls.first - 1 + cls.count]]
        with (ROOT / "translation/Russian" / TABLE).open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream)
            next(rows)
            cls.rows = [row for i, row in enumerate(rows, 1) if cls.first <= i < cls.first + cls.count]

    def assert_batch(self, choices, roles_sha256):
        self.assertEqual(len(self.rows), self.count)
        self.assertTrue([r[0] for r in self.rows] == self.keys)
        fields = json.dumps([r[:-1] for r in self.rows], ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(hashlib.sha256(fields.encode()).hexdigest(), roles_sha256)
        self.assertEqual(sum(r[3] == "CHOICE" for r in self.rows), choices)
        self.assertTrue(all(r[-1].strip() for r in self.rows))

    def approved(self, number):
        key = self.keys[number - 1]
        row = self.rows[number - 1]
        self.assertTrue(row[0] == key and row[-1] and self.fixes.get(key) == row[-1])
        self.assertEqual(hashlib.sha256(row[-1].encode()).hexdigest(), self.approved_text[number])
        return row[-1]


class TestStageSix(DialogueBatch, unittest.TestCase):
    first = FIRST
    count = COUNT
    approved_text = APPROVED_TEXT

    def test_pilot_identity_and_roles(self):
        # Pin the order, area, speakers and line types independently of the Russian wording.
        self.assert_batch(39, "4bc15a2a4b000e23614fc6749b82053047b10f177c2a1cd40f73a593cf489cd3")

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


class TestDialogueBatch09(DialogueBatch, unittest.TestCase):
    # K001 is counted from one without the header.
    first = 53107
    count = 126
    approved_text = {
        19: "615f321051cf8ba8a8a73e4939c25b56d8c6b89a87db8173ca239f38ebe5b28a",
        60: "bcfe1dadbea7e0a100f98f1be0cf4085b02f4988925d01417b4244e805b09e77",
        68: "f944b5c919dd1d62648abc56790c43b1c654e316156186ff8ab45b3c1d7220f5",
        78: "86c7d020684fc51b17b6b117d9d58e74fe3bf949f3b6398f6b24e264d15395ac",
        117: "83bb70a5a908dd466429229b2d1c34e5b07ac5f94f97d115ae531427755bee99",
        123: "14f3364fb97adba9ca4e55588525ee6ca61918af9ee7742c280765bfba160e44",
        126: "02bcecae89e70fc28876feae3afc7aa155e4c99fa101fe7d3f220d51d4f9b67a",
    }

    def test_positions_and_roles(self):
        self.assert_batch(32, "bbcc8c85dafa43c8b535dddc94cec0a0ecdd3f51009e6981cc148ee981116970")

    def test_actions_and_speech(self):
        # The four unchanged alternatives use the same verb as six corrected ones.
        for number in (19, 43, 49, 54, 60, 68, 78, 114, 117, 123):
            with self.subTest(number=number):
                row = self.rows[number - 1]
                text = self.approved(number) if number in self.approved_text else row[-1]
                self.assertTrue(row[3] == "CHOICE" and text.startswith("(Отправить "))
                self.assertTrue(text.count(".) «") == 1 and text.endswith("»"))
        text = self.approved(126)
        self.assertTrue(self.rows[125][3] == "CHOICE")
        self.assertTrue(text.startswith("(Убрать ") and text.endswith(".)"))
        self.assertTrue("«" not in text and "»" not in text)

    def test_parallel_entries_keep_separate_keys(self):
        for group in ((43, 49), (48, 53, 58, 65, 73, 83, 116, 119, 125), (97, 99)):
            with self.subTest(group=group):
                cells = [self.rows[i - 1] for i in group]
                self.assertEqual(len({r[0] for r in cells}), len(group))
                # K097 is under review. Do not require its wording to match K099.
                if 97 not in group:
                    self.assertEqual(len({r[-1] for r in cells}), 1)

    def test_embedded_quotes_keep_sentence_period(self):
        for number in (88, 89):
            with self.subTest(number=number):
                text = self.rows[number - 1][-1]
                self.assertTrue("«" in text and not text.startswith("«") and text.endswith("»."))


class TestDialogueBatch10(DialogueBatch, unittest.TestCase):
    # L001 is counted from one without the header.
    first = 17426
    count = 113
    approved_text = {
        12: "ad130a727221849c73733a39fdcdc6c838842979dea5d2a81e296f950fc261f8",
        21: "8e956c868943083a5e15e14b70e13c69b33725d32b6726db4beff564038549cb",
        22: "eb3a5daf89c9dd3d1334e5a02654c3aacc6591d26eca7105252961b32c5f3d9d",
        23: "9488a47d1bdcaf38885f1305006efd5c98f346bb2b0128d3a10fdc8126c4202f",
        26: "e4656d8e21b5fed3ba3728a45d69d0de7004604d9c7a028d62fcb6e0be0d2d1a",
        29: "b3ef5b4d443953a2e70f19a19d571823b4f7f582a979efc7ca082461856a4ba5",
        32: "0dc271de9ac98e2648c7c5adf3afbe8852fad22da2c7f6e2b4edd7a3e0f40389",
        41: "dad5dda01c12f4c912a7061178b064c3b65c3dd4c183a5965bc8848debde9cb0",
        60: "38296bb8be9aefd9c879fd4362980fba1ca103a39b9a388d8adf2d2e12c0b6a7",
        64: "891dfcb7d956e2fd158fca64d4977df1cfe9fb520c3f8177de2c1a80ecfa3fbc",
        66: "891dfcb7d956e2fd158fca64d4977df1cfe9fb520c3f8177de2c1a80ecfa3fbc",
        80: "0d54cdb4889ea3cbddc08687a442ee0dd24ccf43efedcf23b61fa23c4ff3d499",
    }

    def test_positions_and_roles(self):
        self.assert_batch(35, "1d365cedc594528e6395748fb9562ea765470a9e5f2059a75dd332e6742eb0e3")

    def test_all_approved_bindings(self):
        self.assertEqual(set(self.approved_text), {12, 21, 22, 23, 26, 29, 32, 41, 60, 64, 66, 80})
        for number in self.approved_text:
            with self.subTest(number=number):
                self.approved(number)

    def test_quote_boundaries(self):
        for number in (12, 21, 23, 26, 29, 32, 41):
            with self.subTest(number=number):
                row = self.rows[number - 1]
                speech, separator, action = row[-1].partition(" (")
                self.assertTrue(row[3] == "CHOICE" and speech.startswith("«") and speech.endswith(".»"))
                self.assertEqual(bool(separator), number in (23, 32))
                if separator:
                    self.assertTrue(action.endswith(".)") and action.split()[0].endswith("ть"))
        nested = self.rows[21][-1]
        self.assertEqual("".join(c for c in nested if c in "«»„“"), "«„“»")
        self.assertTrue(nested.endswith("“.»"))

    def test_action_matches_longer_option(self):
        text = self.rows[63][-1]
        self.assertTrue(text.startswith("(") and text.endswith(".)"))
        self.assertTrue(self.rows[69][-1].endswith(" " + text[1:].lower()))

    def test_repeated_text_keeps_individual_keys(self):
        for group in ((16, 17), (64, 66), (65, 69), (99, 102, 104, 106)):
            with self.subTest(group=group):
                cells = [self.rows[i - 1] for i in group]
                self.assertEqual(len({r[0] for r in cells}), len(group))
                self.assertEqual(len({r[-1] for r in cells}), 1)
