"""Regression checks for the first four stage 5 tables, without printing game text."""
import csv
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TABLES = ("QuestPoints.csv", "UIElements.csv", "Feats.csv", "SpellTexts.csv")


class TestStageFive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixes = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())
        cls.index = json.loads((ROOT / "translation/keys.json").read_bytes())
        cls.texts = {}
        for name in TABLES:
            with (ROOT / "translation/Russian" / name).open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream)
                next(rows)
                cls.texts[name] = {r[0]: r[-1] for r in rows if r[0]}

    def approved(self, table, row):
        # The source index includes separators. Positions are one-based, without the header.
        name = TABLES[table]
        key = self.index[name][row - 1][0]
        self.assertTrue(key and key in self.fixes[name])
        value = self.texts[name][key]
        self.assertTrue(value and self.fixes[name][key] == value)
        return value

    def test_journal_preserves_aspect_without_redundancy(self):
        for row, verb in ((37, "спустился"), (39, "спускался")):
            text = self.approved(0, row)
            self.assertTrue(verb + "." in text)
            self.assertFalse(verb + " вниз" in text)

    def test_journal_observation_and_reaction(self):
        seen = self.approved(0, 31)
        self.assertTrue(seen.endswith("В последний раз видели, как он спускался."))
        reaction = self.approved(0, 181)
        self.assertTrue(reaction.endswith("То, что ты увидел, потрясло тебя."))

    def test_journal_matching_scope(self):
        name = TABLES[0]
        earlier = self.texts[name][self.index[name][121][0]]
        later = self.approved(0, 127)
        self.assertTrue("полностью осветить" in earlier)
        self.assertTrue("смогут полностью осветить" in later)
        self.assertTrue(", что ты принёс " in later)

    def test_journal_warning_and_duration(self):
        warning = self.approved(0, 201)
        self.assertTrue("будь готов: " in warning and "может" in warning)
        duration = self.approved(0, 217)
        self.assertTrue("Работы на день — точнее, до " in duration)

    def test_journal_purpose_uses_singular(self):
        self.assertTrue("Всё ради того, чтобы" in self.approved(0, 263))

    def test_save_help_matches_limit_label(self):
        for row, kind in ((62, "быстрых сохранений"), (64, "автосохранений")):
            text = self.approved(1, row)
            self.assertTrue(text.startswith("Задай лимит " + kind + "."))

    def test_count_is_consistent_across_cards(self):
        self.assertTrue(self.approved(2, 96).startswith("Число "))
        other = self.index[TABLES[2]][92][0]
        self.assertTrue("число" in self.texts[TABLES[2]][other].lower().split())

    def test_duration_matches_equivalent_fields(self):
        name = TABLES[3]
        for row, peers in ((92, (95, 96)), (93, (73,))):
            lines = self.approved(3, row).splitlines()
            self.assertEqual(len(lines), 6)
            self.assertFalse(lines[-1].endswith("."))
            for peer in peers:
                key = self.index[name][peer - 1][0]
                self.assertTrue(lines[-1] == self.texts[name][key].splitlines()[-1])
        self.assertTrue(" нужно " in self.approved(3, 92).splitlines()[4])

    def test_linked_cards_have_unique_matching_targets(self):
        feats, spells = (self.texts[name] for name in TABLES[2:])
        titles = {key for key in feats if not key.endswith("_DESC")}
        self.assertEqual(len(titles), 52)
        self.assertTrue({key + "_DESC" for key in titles} == set(feats) - titles)
        groups = {}
        for key in spells:
            # Two standalone hints do not belong to a numbered card.
            if key.count("_") == 1:
                group, number = key.split("_")
                groups.setdefault(group, set()).add(number)
        self.assertEqual(len(groups), 3)
        self.assertTrue(all(len(numbers) == 34 for numbers in groups.values()))
        self.assertEqual(len({frozenset(numbers) for numbers in groups.values()}), 1)
