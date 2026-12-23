"""Regression checks for the reviewed links in local patch 01."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def contains(text, phrase):
    # A shared stem alone is insufficient to identify a name.
    return bool(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text))


class TestReviewedLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(path):
            return json.loads((ROOT / path).read_text(encoding="utf-8"))

        cls.cases = read("tests/patch_01.json")
        cls.fixes = read("src/voice/manual_fixes.json")
        cls.glossary = read("src/voice/glossary.json")
        cls.text = {}
        for path in (ROOT / "translation/Russian").glob("*.csv"):
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream)
                next(rows)
                cls.text[path.stem] = {r[0]: r[-1] for r in rows if r[0]}

    def test_name_and_references(self):
        names = self.cases["names"]
        self.assertEqual(len(names["entries"]), 18)
        self.assertTrue(names["preferred"] in self.glossary.values())
        for table, key in names["entries"] + names["references"]:
            text = self.text[table][key]
            self.assertTrue(contains(text, names["preferred"]))
            for alias in names["aliases"]:
                self.assertFalse(contains(text, alias))

    def test_similar_word_is_distinct(self):
        names = self.cases["names"]
        key, word = names["control"]
        text = self.text["Dialogs"][key]
        self.assertTrue(contains(text, word))
        self.assertFalse(contains(text, names["preferred"]))

    def test_long_short_and_declined_forms(self):
        places = self.cases["places"]
        area, short, declined = places["forms"]
        self.assertTrue(self.text["MiscTexts"][places["label"]] == area)
        self.assertTrue(contains(self.text["Dialogs"][places["sign"]], short))
        self.assertTrue(contains(self.text["Dialogs"][places["reference"]], declined))
        self.assertEqual(len(places["entries"]), 10)
        for table, key, form in places["entries"]:
            text = self.text[table][key]
            self.assertTrue(contains(text, form))
            self.assertFalse(places["alternative"] in text)

    def test_card_titles_and_choices(self):
        labels = self.cases["labels"]
        self.assertEqual(len(labels), 17)
        for index, (key, card, title, inflected) in enumerate(labels):
            self.assertTrue(self.text["Feats"][card] == title)
            text = self.text["Dialogs"][key]
            if index < 13:
                self.assertTrue(text.startswith(title + " — "))
            else:
                self.assertTrue(f"<b>{inflected or title}</b>" in text)
        for key, form in self.cases["related"]:
            self.assertTrue(f"<b>{form}</b>" in self.text["Dialogs"][key])

    def test_reviewed_rule(self):
        key, approved = self.cases["rule"]
        self.assertTrue(self.text["Feats"][key] == approved)

    def test_reviewed_rows_survive_manual_pass(self):
        entries = self.cases["sync"]
        self.assertEqual(len({tuple(row) for row in entries}), 52)
        for table, key in entries:
            self.assertTrue(self.fixes[table + ".csv"][key] == self.text[table][key])

    def test_complete_quoted_lines(self):
        keys = self.cases["speech_endings"]
        self.assertEqual(len(set(keys)), 3)
        for key in keys:
            line = self.text["Dialogs"][key]
            self.assertTrue(line.startswith("«") and line.endswith(".»"))
