"""Regression checks for the dialogue batches. No lines or scene keys in failures."""
import csv
import hashlib
import json
import re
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

    def assert_same_text(self, group):
        with self.subTest(group=group):
            cells = [self.rows[i - 1] for i in group]
            self.assertEqual(len({r[0] for r in cells}), len(group))
            self.assertEqual(len({r[-1] for r in cells}), 1)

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
            self.assert_same_text(group)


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
            self.assert_same_text(group)


class TestDialogueBatch11(DialogueBatch, unittest.TestCase):
    # M001 is counted from one without the header.
    first = 43658
    count = 154
    approved_text = {
        12: "1c734323b78ccfcc48da8c86abc5ec5ab3e32f7f448535c191ba9e1c54a313a1",
        13: "7df34ff31cc3fb68cb3edcc1a49c389fffc1e9299a3641b1fbc4872467c26b29",
        37: "6b213d149bb1251d35aa67915077559423fbaa00cd64d167f8621a17ad9ffbd2",
        45: "fed9c48eddbf833672d5d00ac2e57f0e8fb78e7bd36c15e33b1c251d3128904a",
        75: "f2fbb8a761fa9b732021d0946f4b479a451a7bddec1ed331d80b245e97f4674c",
        85: "d4455eb15fbbb733d5cb28d5754cc2bdc99be4bdfcace4041ceab5a6229cdfab",
        105: "687839caa1736d28cd9681489df8c2a14b278df36d964efb5b9ac65aa09318d8",
        152: "dfefaf2d1a9e34038bf6e3c4048ef3cd9feb64a797743e26741da3470f3fb1e8",
    }

    def test_positions_and_roles(self):
        self.assert_batch(56, "90842a4460282778a90f2e5e750ec87770cc30d7ac70497542c5b3a23b3c23b5")

    def test_all_approved_bindings(self):
        self.assertEqual(set(self.approved_text), {12, 13, 37, 45, 75, 85, 105, 152})
        for number in self.approved_text:
            with self.subTest(number=number):
                self.approved(number)

    def test_speaker_and_addressee_agreement(self):
        question, answer = self.rows[11][-1], self.rows[12][-1]
        self.assertTrue(question.endswith("ла?»") and answer.endswith("ла.»"))
        self.assertTrue(question.split()[-1][:-2] == answer.split()[-1][:-2])
        self.assertTrue(self.rows[34][-1].endswith("ая.»"))
        self.assertTrue(self.rows[36][-1].endswith("ый.»"))
        self.assertTrue(self.rows[44][-1].endswith("ба.»"))
        first, parallel = self.rows[74][-1].split(), self.rows[88][-1].split()
        self.assertTrue(len(first) > 10 and parallel and first[10] == parallel[-1][:-2])
        self.assertTrue(self.rows[84][-1].partition(" (")[0].endswith("ена?»"))
        self.assertTrue(self.rows[104][-1].endswith("ен.»"))

    def test_parenthetical_actions(self):
        speech, separator, action = self.rows[84][-1].partition(" (")
        self.assertTrue(speech.startswith("«") and separator and action.endswith(".)"))
        self.assertTrue(action.split()[0].endswith("ться"))
        text = self.rows[151][-1]
        self.assertTrue(text.startswith("(") and text.endswith(".)"))
        tokens = text.split()
        self.assertTrue(len(tokens) > 4 and all(tokens[i].endswith("ть") for i in (0, 4)))

    def test_repeated_alternatives(self):
        for group in ((11, 36, 51), (16, 27), (52, 101)):
            self.assert_same_text(group)


class TestDialogueBatch12(DialogueBatch, unittest.TestCase):
    # N001 is counted from one without the header.
    first = 49483
    count = 112
    approved_text = {
        25: "5fd95bb1733ca6b542d36818e8ca8433107f222ab5bbf054f38310fa4860bdf2",
        71: "7140d88f508f81d3c388448c0bf06fa668f924c1aceedf8ac624ac11ee35a127",
        77: "5228042cea09b4481e2c5111a882898d742d25e03dc0f3c77d9712a0f0b43a48",
        96: "b501cb379ff4004263a30d76454ae135931126733d239712132dcc363bdfc3c3",
        108: "fbab5bd3e6b6b17625ad28e41760070af0fd17f841b5a3c97159a323499cdbd4",
    }

    def test_positions_and_roles(self):
        self.assert_batch(41, "602014ea3e46ee047510931640149aa76b55183e2d4c2a7f91b93327d3c2d389")

    def test_all_approved_bindings(self):
        self.assertEqual(set(self.approved_text), {25, 71, 77, 96, 108})
        for number in self.approved_text:
            with self.subTest(number=number):
                self.approved(number)

    def test_hesitation_keeps_repetition_and_distinct_endings(self):
        first, second = self.rows[70][-1], self.rows[76][-1]
        self.assertTrue(first.endswith("—»") and second.endswith("…»"))
        self.assertTrue(first.startswith(second[:-1]))
        self.assertEqual((first.count("…"), second.count("…")), (2, 2))
        parts = first[:-2].split("… ")
        self.assertTrue(len(parts) == 3 and parts[1] == parts[2] and parts[1])
        self.assertTrue(self.rows[70][2] == self.rows[76][2])
        # The internal pause in N042 separates a deliberate verb repetition.
        left, pause, right = self.rows[41][-1].partition("… ")
        before, after = left.split(), right.split()
        self.assertTrue(pause and before and after and before[-1] == after[0])

    def test_speech_and_insert_boundaries(self):
        quote = self.rows[24][-1]
        self.assertTrue(": «" in quote and quote.endswith(".»"))
        parts = self.rows[95][-1].split(" — ")
        self.assertTrue(len(parts) == 3 and len(parts[1].split()) == 3)
        choice = self.rows[107]
        cue, separator, speech = choice[-1].partition(".) «")
        self.assertTrue(choice[3] == "CHOICE" and cue.startswith("(") and cue.endswith("ть"))
        self.assertTrue(separator and speech.endswith(".»") and len(speech.split()) == 1)

    def test_repeated_alternatives(self):
        for group in ((1, 8), (31, 48), (44, 80), (50, 53), (54, 72, 109), (90, 94, 100)):
            self.assert_same_text(group)


class TestDialogueBatch13(DialogueBatch, unittest.TestCase):
    # O001 is counted from one without the header.
    first = 23875
    count = 126
    approved_text = {
        5: "e62fd92825f621683aa03205576248c713d6b2fc391d2a96f8ce20feaad68fad",
        85: "f72792b77da4531a85c1bc021bc8a8647efc64789197e0c6789dcd5422fce1bd",
    }

    def test_positions_and_roles(self):
        self.assert_batch(39, "6f641d400f7d4089569e44ee4998920263cae74b51642e0a2997c5bbca5475e8")

    def test_all_approved_bindings(self):
        self.assertEqual(set(self.approved_text), {5, 85})
        for number in self.approved_text:
            with self.subTest(number=number):
                self.approved(number)

    def test_action_and_direct_address(self):
        action, question = self.rows[4], self.rows[84]
        self.assertTrue(action[3] == question[3] == "CHOICE")
        self.assertTrue(action[-1].startswith("(") and action[-1].endswith(".)"))
        self.assertTrue(action[-1].split()[0].endswith("ть"))
        self.assertTrue(question[-1].startswith("«") and question[-1].endswith("ен?»"))
        self.assertTrue(len(question[-1].split()) == 2)

    def test_repeated_alternatives(self):
        for group in ((6, 119), (31, 33, 35, 45), (40, 67), (57, 116), (120, 125)):
            self.assert_same_text(group)
        # One repeated answer also occurs in the other role.
        self.assertTrue(self.rows[30][3] == "LINE" and self.rows[44][3] == "CHOICE")


class TestDialogueBatch14(DialogueBatch, unittest.TestCase):
    # The source offset and the P numbers count data rows from one.
    first = 59583
    count = 677
    approved_text = {
        35: "ee5799ae856c3b90a8ca0b946ac237b5e43a5defb458aaa0f0c3573302a9e218",
        37: "1d7e70d3394cb796c62bbf158b734e3aa15403e189dce7f69aab9904b5ac322d",
        67: "24605ba10ca0f2ae7636ffb3e3337e6ef77cbbfcc34086e458243831de05afe6",
        133: "c7a810dedc53e7435e83f5060abe9ffdb628dc4bf936b072350fbf9e9f321402",
        137: "211d910e04ac19ce0f5af2ad95750851348e53c1465f1d58b0e89dfe99ccb9fb",
        226: "706d8d9d111e4995dac59fe62c8ff92df310c8059ba8e33009e5b4f31a14ed7e",
        228: "6f03f34c372e137252af59162847ea4f0596bee6136ea287828ccd98ff0ef801",
        324: "27b05968e56915fd63cde65e2bcc716ebe582bea3e8d5e78de8066f22b792a0b",
        339: "449b75495dba4848342e17d4a852b7ae033b7d79d4711671429b508e00e811b2",
        520: "2ebfeb034e5c8342b8ac2d5aecf0251728d959574ef7baeeaa304e53ac22271c",
        521: "6d74d330b1a4eca46fdffb710df3d232c02d536b83e35b0794f63f420ba6bef3",
        581: "19c792bc27279dc44febaa61b4c32239ef9fe2bbff97b65d8a58a9f712999ebb",
        582: "7c63cdb5bcef9aa650c2915f7047370131ffea8c8555beb69b73b90d12c7d8eb",
    }

    def test_positions_and_roles(self):
        self.assert_batch(218, "34ab9a0e08a9c377f4098ca6759a87406d8036f43a2b06f660dbb5a8859d857b")

    def test_all_approved_bindings(self):
        self.assertEqual(set(self.approved_text), {
            35, 37, 67, 133, 137, 226, 228, 324, 339, 520, 521, 581, 582,
        })
        for number in self.approved_text:
            with self.subTest(number=number):
                self.approved(number)

    def test_agreement_across_turns(self):
        # The same forms recur in separate turns, sometimes under a different speaker.
        for first, left, other, right in ((35, 6, 459, 7), (37, 3, 603, 5),
                                          (137, 6, 42, 5), (520, 3, 521, 1)):
            with self.subTest(pair=(first, other)):
                a, b = (re.findall(r"[А-Яа-яЁё]+", self.rows[i - 1][-1]) for i in (first, other))
                self.assertGreater(len(a), left)
                self.assertGreater(len(b), right)
                self.assertTrue(a[left].lower() == b[right].lower())
        self.assertTrue(self.rows[580][3] == "CHOICE" and self.rows[581][3] == "LINE")

    def test_actions_and_speech_boundaries(self):
        for number, ending in ((67, "ться"), (133, "ть"), (324, "ть")):
            with self.subTest(number=number):
                row = self.rows[number - 1]
                before, bracket, action = row[-1].partition("(")
                self.assertTrue(row[3] == "CHOICE" and bracket and action.endswith(".)"))
                self.assertTrue(action.split() and action.split()[0].endswith(ending))
                self.assertEqual(bool(before), number == 133)
        self.assertTrue(self.rows[227][-1][2:4] == "— ")
        self.assertTrue(self.rows[338][-1].endswith("</i>.»"))

    def test_repeated_alternatives(self):
        # Keep distinct keys even when the displayed text converges after editing.
        groups = (
            (1, 182),
            (2, 183),
            (3, 184),
            (4, 185),
            (5, 186),
            (6, 187),
            (7, 188),
            (10, 191),
            (11, 192),
            (12, 193),
            (13, 194),
            (14, 195),
            (15, 196),
            (16, 197),
            (77, 121, 357, 410),
            (153, 620),
            (167, 324),
            (168, 438),
            (232, 362),
            (233, 363),
            (234, 364),
            (235, 365),
            (236, 366),
            (237, 327, 367, 495, 535, 575, 618, 626, 628, 666),
            (247, 263),
            (248, 264),
            (249, 265),
            (250, 266),
            (251, 405),
            (252, 268),
            (253, 269),
            (254, 270),
            (255, 408),
            (256, 370),
            (260, 383),
            (261, 384),
            (271, 389),
            (296, 436, 595),
            (304, 500, 504, 518, 630, 632, 664),
            (387, 406),
            (388, 407),
            (409, 442),
            (455, 456),
            (496, 506),
            (501, 511),
        )
        self.assertEqual(len(groups), 45)
        for group in groups:
            self.assert_same_text(group)
