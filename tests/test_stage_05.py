"""Regression checks for the stage 5 tables, without printing game text."""
import csv
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TABLES = (
    "QuestPoints.csv", "UIElements.csv", "Feats.csv", "SpellTexts.csv",
    "Popups.csv", "ItemTexts.csv", "Glossary.csv", "MiscTexts.csv", "SheetInfo.csv",
)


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

    def test_ui_language_and_background_help(self):
        language = self.approved(1, 45)
        self.assertTrue(language.startswith("Игра изначально рассчитана на английский язык."))
        audio = self.approved(1, 80)
        self.assertTrue(audio.startswith("Выбери, останется ли звук, когда "))
        self.assertTrue(" или " in audio)

    def test_ui_addresses_one_player(self):
        light = self.approved(1, 66)
        self.assertTrue(light.startswith("Включи ") and "предпочитаешь " in light)
        for row, ending in ((188, "кнопку"), (233, "клавишу")):
            with self.subTest(row=row):
                self.assertTrue("Нажми любую " + ending in self.approved(1, row))

    def test_ui_display_modes_and_parameters(self):
        name = TABLES[1]
        keys = [self.index[name][row - 1][0] for row in (74, 179, 180, 181)]
        self.assertEqual(len({key.rsplit("_", 1)[0] for key in keys}), 1)
        mode = self.approved(1, 74)
        self.assertTrue(mode.startswith("Выбери режим: ") and "полноэкранное окно" in mode)
        self.assertTrue(self.texts[name][keys[2]].lower() == "без рамки" and "без рамки" in mode)
        self.assertTrue(self.approved(1, 76).startswith("Выбери разрешение для "))
        self.assertTrue(self.approved(1, 78).startswith("Выбери частоту "))

    def test_key_assignment_refers_to_button(self):
        name = TABLES[1]
        for row, adjective in ((101, "основную"), (102, "дополнительную")):
            with self.subTest(row=row):
                slot = self.index[name][row - 5][0]
                prompt = self.index[name][row - 1][0]
                self.assertTrue(slot.split("_")[-1] == prompt.split("_")[-1])
                self.assertTrue(self.approved(1, row) == f"Выбери {adjective} кнопку для действия.")

    def test_ui_threshold_includes_equality(self):
        text = self.approved(1, 235)
        self.assertTrue("Если выпавшее число равно КС (классу сложности) или выше," in text)

    def test_ui_heading_matches_explanation_and_label(self):
        name = TABLES[1]
        title, body = (self.index[name][i - 1][0].rsplit("_", 1)[1] for i in (292, 293))
        self.assertTrue(title == body)
        with (ROOT / "translation/Russian/MiscTexts.csv").open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            next(reader)
            labels = [r[-1] for r in reader if r[0].casefold() == title.casefold()]
        self.assertEqual(len(labels), 1)
        self.assertTrue(labels[0] and labels[0] in self.approved(1, 292))
        self.assertTrue(self.approved(1, 293).startswith(labels[0] + " — "))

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

    def test_rule_sentence_boundary_survives_fixture_changes(self):
        # The old fixture lost a full stop along with the table and the overrides.
        text = self.approved(2, 94)
        self.assertTrue("мастерства. При " in text)
        self.assertTrue("больший из двух модификаторов" in text)
        self.assertEqual(text.count(". "), 1)

    def test_feat_quantity_and_scope(self):
        distribution = self.approved(2, 89)
        self.assertTrue("по одной дополнительной" in distribution)
        self.assertTrue(distribution.endswith("каждого доступного тебе уровня."))
        self.assertTrue(self.approved(2, 103).startswith("При расчёте числа "))

    def test_rest_term_and_time_relations(self):
        term = "долгого отдыха"
        name = TABLES[1]
        for row in (51, 263):
            key = self.index[name][row - 1][0]
            self.assertTrue(term in self.texts[name][key].lower())
        for row in (92, 93):
            with self.subTest(row=row):
                self.assertTrue("После " + term in self.approved(2, row))
        spell = self.approved(3, 52)
        self.assertTrue("до следующего " + term in spell)
        self.assertTrue("после " + term in spell)
        self.assertEqual(spell.count(term), 2)

    def test_spell_modifier_and_glossary_term(self):
        check = self.approved(3, 37)
        self.assertTrue("рука может использовать твой модификатор" in check)
        glossary = json.loads((ROOT / "src/voice/glossary.json").read_bytes())
        entries = [v.lower() for k, v in glossary.items() if k.lower() == "proficiency bonus"]
        self.assertTrue(entries == ["бонус мастерства"])
        self.assertTrue(entries[0] + " удваивается" in self.approved(3, 55))

    def test_threshold_applies_to_amount(self):
        text = self.approved(3, 59)
        self.assertTrue("Если число хитов цели падает до 0," in text)
        self.assertTrue("в свой следующий ход ты можешь" in text)

    def test_center_follows_the_actor(self):
        phrase = "движется вместе с тобой, и ты остаёшься в её центре."
        for row in (61, 62):
            with self.subTest(row=row):
                self.assertTrue(phrase in self.approved(3, row))

    def test_linked_cards_have_unique_matching_targets(self):
        feats, spells = (self.texts[name] for name in TABLES[2:4])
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

    def test_popup_and_glossary_spelling(self):
        for table, row, word in (
            (4, 91, "изображён"), (4, 190, "Стёрлось"),
            (6, 415, "унёс"), (6, 2017, "разжёгшая"),
        ):
            with self.subTest(table=table, row=row):
                self.assertTrue(word in self.approved(table, row).replace(",", " ").replace(".", " ").split())

    def test_item_descriptions_and_repeated_forms(self):
        self.assertTrue("чувствуешь," in self.approved(5, 39).split())
        for row in (377, 378, 379):
            with self.subTest(row=row):
                self.assertTrue("подготовленных заклинаний" in self.approved(5, row))
        self.assertTrue(self.approved(5, 377) == self.approved(5, 378))

    def test_item_frequency_and_gradual_effect(self):
        self.assertTrue("один раз за долгий или короткий отдых" in self.approved(5, 49))
        text = self.approved(5, 366)
        self.assertTrue(text.startswith("Постепенно восстанавливает "))
        self.assertFalse("со временем" in text)

    def test_short_check_labels_follow_the_interface(self):
        upper, lower = self.approved(7, 3), self.approved(7, 4)
        self.assertTrue(upper == "КС" and lower == upper.lower())
        for table, row in ((7, 414), (7, 499), (1, 235), (1, 241)):
            key = self.index[TABLES[table]][row - 1][0]
            self.assertTrue(upper in self.texts[TABLES[table]][key])

    def test_full_and_compact_labels_retain_the_outcome(self):
        for row, number in ((26, "20"), (28, "1")):
            with self.subTest(row=row):
                self.assertTrue(self.approved(7, row) == "НАТ " + number)
                self.assertTrue(self.approved(7, row + 1) == "Натуральная " + number)

    def test_hint_prefix_uses_one_real_line_break(self):
        # The two substitutions precede the same instructions as the plain version.
        body = self.approved(7, 504)
        self.assertTrue(self.approved(7, 505) == "{0}/{1}\n" + body)

    def test_level_labels_preserve_the_level_and_placeholder(self):
        for row, level in ((1344, "1"), (1345, "2"), (1346, "3")):
            with self.subTest(row=row):
                self.assertTrue(self.approved(7, row) == "Ячейки заклинаний " + level + "-го уровня +{0}")

    def test_sheet_title_and_cost_use_the_same_resource(self):
        self.assertTrue(self.approved(8, 256).lower() == "кости хитов")
        text = self.approved(8, 257)
        for part in (
            "Потрать одну кость хитов, чтобы отдохнуть час.",
            "случайную ячейку заклинания", "все проваленные проверки характеристик",
            "Кости хитов восстанавливаются во время долгого отдыха.",
            "Максимальное число костей хитов",
        ):
            self.assertTrue(part in text)
