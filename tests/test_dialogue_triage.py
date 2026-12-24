"""Анонимная регрессия для локальной сборки. Текст реплик в отчёт не попадает."""
import contextlib
import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src/ebru"))
import dialogue_triage as dt
from typo_normalise import normalise


class TestDialogueTriage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, _, cls.ledger, cls.seen = dt.load(ROOT)
        cls.batch16 = {r["id"]: r for r in cls.ledger if dt.batch_prefix(r["id"]) == "T"}
        cls.batch17 = {r["id"]: r for r in cls.ledger if dt.batch_prefix(r["id"]) == "U"}
        cls.batch18 = {r["id"]: r for r in cls.ledger if dt.batch_prefix(r["id"]) == "V"}
        cls.study = [r for r in cls.ledger if dt.batch_prefix(r["id"]) == "S"]

    def test_blind_groups(self):
        self.assertEqual([r["id"] for r in self.study], [f"S{i:03}" for i in range(1, 501)])
        counts = dt.summarise(self.study)
        self.assertEqual({name: (c["edited"], c["pending_source"], c["kept"])
                          for name, c in counts.items()}, {
            "Контроль": (2, 2, 296), "Смысл": (6, 5, 49), "Согласование": (0, 3, 6),
            "Действие": (37, 17, 0), "Оформление": (73, 2, 2),
        })
        self.assertEqual([e["id"] for e in self.study if e["priority"] == "P1"], ["S241", "S432"])
        with self.assertRaises(SystemExit):
            dt.summarise([dict(self.study[0], group="unknown")])

    def test_bindings_and_scope(self):
        manual = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())["Dialogs.csv"]
        self.assertEqual(len(self.rows), 76410)
        self.assertEqual(sum(bool(r[-1].strip()) for r in self.rows), 76409)
        self.assertEqual(len(self.seen), 4462)
        self.assertEqual(Counter(self.rows[int(r["position"]) - 1][3] for r in self.study),
                         {"LINE": 316, "CHOICE": 184})
        totals = Counter()
        for item in self.study:
            row = self.rows[int(item["position"]) - 1]
            self.assertEqual(item["status"] == "edited", bool(item["edits"]))
            if item["status"] == "edited":
                self.assertTrue(manual.get(row[0]) == row[-1], item["id"])
                totals.update(item["edits"].split())
        self.assertEqual(totals, {"action": 39, "speech": 77, "break": 3, "agreement": 2})
        for altered in ([self.study[0]] * 2, [dict(self.study[0], row_sha256="changed")]):
            with self.assertRaises(SystemExit):
                dt.reviewed(self.rows, altered)

    def test_batch_prefix(self):
        ledger = [{"id": "S001"}]
        self.assertEqual(dt.choose_prefix(ledger), "T")
        ledger.append({"id": "T001"})
        self.assertEqual(dt.choose_prefix(ledger), "U")
        for value in ("A", "S", "T", "u", "../../", "", "AAA"):
            with self.assertRaises(SystemExit):
                dt.choose_prefix(ledger, value)
        self.assertEqual(dt.choose_prefix(ledger, "TA"), "TA")
        ledger.extend({"id": letter + "001"} for letter in "UVWXYZ")
        self.assertEqual(dt.choose_prefix(ledger), "AA")
        ledger.append({"id": "AA500"})
        self.assertEqual(dt.choose_prefix(ledger), "AB")
        with self.assertRaises(SystemExit):
            dt.choose_prefix(ledger, "AA")

    def test_batch_16_outcomes(self):
        self.assertEqual(list(self.batch16), [f"T{i:03}" for i in range(1, 501)])
        counts = dt.summarise(self.batch16.values())
        self.assertEqual(dict(counts), {
            "Смысл": {"edited": 72, "pending_source": 26, "kept": 302},
            "Контроль": {"edited": 3, "pending_source": 1, "kept": 96},
        })
        urgent = {"neg_short", "condition", "recipient"}
        for k, item in self.batch16.items():
            self.assertEqual(bool(urgent.intersection(item["signals"].split())),
                             item["group"] == "Смысл", k)
        deferred = {k: v["priority"] for k, v in self.batch16.items() if v["status"] == "pending_source"}
        self.assertEqual(Counter(deferred.values()), {"P1": 2, "P2": 22, "P3": 3})
        self.assertEqual({k for k in deferred if deferred[k] == "P1"}, {"T374", "T424"})

    def test_batch_16_bindings(self):
        manual = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())["Dialogs.csv"]
        types, changes = Counter(), Counter()
        digest = hashlib.sha256()
        for k, item in self.batch16.items():
            row = self.rows[int(item["position"]) - 1]
            types[row[3]] += 1
            self.assertEqual(item["status"] == "edited", bool(item["edits"]), k)
            if item["status"] == "edited":
                self.assertTrue(manual.get(row[0]) == row[-1], k)
                changes.update(item["edits"].split())
            # Сверяем привязку к первому слепому решению независимо от манифеста упаковки.
            digest.update(json.dumps(item, sort_keys=True).encode("utf-8"))
        self.assertEqual(types, {"LINE": 283, "CHOICE": 217})
        self.assertEqual(changes, {"speech": 58, "action": 20, "agreement": 1})
        self.assertEqual(digest.hexdigest(), "4ce1618fe3670f6f0e47fc19696001addb6d7fcded907987fd1529257cb637ec")

    def test_batch_16_speech_and_actions(self):
        def text(k):
            return dt.plain(self.rows[int(self.batch16[k]["position"]) - 1][-1])

        for k, entry in self.batch16.items():
            if "speech" in entry["edits"]:
                self.assertTrue(".»" in text(k) and "»." not in text(k), k)
        for k in ("T090", "T122", "T348"):
            self.assertIn("».", text(k), k)
            self.assertEqual(self.batch16[k]["status"], "kept")
        variants = ("T092", "T265", "T279", "T356")
        tails = [text(k).rpartition("(")[2] for k in variants]
        self.assertTrue(all(t.endswith(".)") for t in tails))
        self.assertEqual(len(set(tails)), 1)
        self.assertEqual(len({text(k).partition("(")[0] for k in variants}), 4)
        self.assertTrue(all("action" in self.batch16[k]["edits"] for k in variants))
        self.assertEqual(self.batch16["T314"]["edits"], "agreement")
        self.assertEqual(self.batch16["T179"]["status"], "kept")
        self.assertEqual(self.batch16["T316"]["status"], "pending_source")

    def test_batch_17_outcomes(self):
        self.assertEqual(list(self.batch17), [f"U{i:03}" for i in range(1, 1001)])
        counts = dt.summarise(self.batch17.values())
        self.assertEqual(dict(counts), {
            "Смысл": {"edited": 124, "pending_source": 37, "kept": 639},
            "Контроль": {"pending_source": 2, "kept": 198},
        })
        urgent = {"neg_short", "condition", "recipient"}
        for k, item in self.batch17.items():
            self.assertEqual(bool(urgent.intersection(item["signals"].split())),
                             item["group"] == "Смысл", k)
        deferred = {k: v["priority"] for k, v in self.batch17.items() if v["status"] == "pending_source"}
        self.assertEqual(Counter(deferred.values()), {"P1": 8, "P2": 22, "P3": 9})
        self.assertEqual({k for k in deferred if deferred[k] == "P1"},
                         {"U157", "U192", "U257", "U258", "U533", "U659", "U830", "U937"})

    def test_batch_17_bindings(self):
        manual = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())["Dialogs.csv"]
        types, changes = Counter(), Counter()
        digest = hashlib.sha256()
        for k, item in self.batch17.items():
            row = self.rows[int(item["position"]) - 1]
            types[row[3]] += 1
            self.assertEqual(item["status"] == "edited", bool(item["edits"]), k)
            if item["status"] == "edited":
                self.assertTrue(manual.get(row[0]) == row[-1], k)
                changes.update(item["edits"].split())
            # Сверяем привязку к первому слепому решению независимо от манифеста упаковки.
            digest.update(json.dumps(item, sort_keys=True).encode("utf-8"))
        self.assertEqual(types, {"LINE": 579, "CHOICE": 421})
        self.assertEqual(changes, {"speech": 93, "action": 24, "agreement": 6,
                                   "syntax": 3, "spelling": 1})
        self.assertEqual(digest.hexdigest(), "35eae6ec337aff282f9f3f0e28b9d6aa51ab82664b320ee1d4e2543c4eb8114d")

    def test_batch_17_form(self):
        def text(k):
            return dt.plain(self.rows[int(self.batch17[k]["position"]) - 1][-1])

        for k, item in self.batch17.items():
            value = text(k)
            if item["status"] == "edited":
                self.assertTrue(value == value.strip(), k)
            if "speech" in item["edits"] and k not in {"U744", "U766"}:
                self.assertTrue(".»" in value and "»." not in value, k)
        self.assertIn("», —", text("U744"))
        self.assertTrue(text("U766").startswith("«") and text("U766").endswith("?»"))
        self.assertIn("».", text("U797"))
        self.assertEqual(text("U541").count(chr(0x119)), 2)
        self.assertTrue(text("U398") == text("U402"))
        self.assertEqual(self.batch17["U1000"]["edits"], "action")
        for k in ("U023", "U071", "U144", "U258", "U501", "U667"):
            self.assertEqual(self.batch17[k]["status"], "pending_source")

    def test_batch_18_outcomes(self):
        self.assertEqual(list(self.batch18), [f"V{i:03}" for i in range(1, 1001)])
        self.assertEqual(dict(dt.summarise(self.batch18.values())), {
            "Контроль": {"edited": 29, "kept": 170, "pending_source": 1},
            "Смысл": {"edited": 170, "kept": 617, "pending_source": 13},
        })
        deferred = Counter(item["priority"] for item in self.batch18.values()
                           if item["status"] == "pending_source")
        self.assertEqual(deferred, {"P3": 4, "P2": 8, "P1": 2})
        for k, item in self.batch18.items():
            self.assertEqual(item["status"] == "edited", bool(item["edits"]), k)
            self.assertEqual(item["group"] == "Контроль", not item["signals"], k)

    def test_batch_18_bindings(self):
        manual = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())["Dialogs.csv"]
        types = Counter()
        digest = hashlib.sha256()
        for k, item in self.batch18.items():
            row = self.rows[int(item["position"]) - 1]
            types[row[3]] += 1
            if item["status"] == "edited":
                self.assertTrue(manual.get(row[0]) == row[-1], k)
                self.assertTrue(row[-1] == row[-1].strip(), k)
            digest.update(json.dumps(item, sort_keys=True).encode("utf-8"))
        self.assertEqual(types, {"LINE": 578, "CHOICE": 422})
        self.assertEqual(digest.hexdigest(), "9d9b2946fd9b84f8c092c173ed90e232242a5625ea043199667c2b4bd18acd2f")

    def test_batch_18_rechecks(self):
        # Решения первого прохода сохраняются для статистики, отпечатки проверяют текущий текст.
        revised = set("J115 K097 N074 P390 S432 U257 U258 U533 U045 U385 U135".split())
        retained = set("S241 T374 T424 U157 U192 U659 U830 U937".split())
        manual = json.loads((ROOT / "src/voice/manual_fixes.json").read_bytes())["Dialogs.csv"]
        reviewed = {r["id"]: r for r in self.ledger if r["id"] in revised or r["id"] in retained}
        self.assertEqual(set(reviewed), revised | retained)
        digest = hashlib.sha256()
        for k in sorted(reviewed):
            entry = reviewed[k]
            self.assertEqual(entry["status"], "kept" if k == "U385" else "pending_source", k)
            if k in revised:
                row = self.rows[int(entry["position"]) - 1]
                self.assertTrue(manual.get(row[0]) == row[-1], k)
            digest.update(json.dumps(entry, sort_keys=True).encode("utf-8"))
        self.assertEqual(digest.hexdigest(), "a0789e6b5fcdf46b121d4fddbea7931a4f76b8e5f684904870efb724e552c120")

    def test_extended_batch(self):
        rows = [[f"private-{i}", "", "", "LINE", "private"] for i in range(1250)]
        signals = defaultdict(set, {"neg_short": set(range(900)), "spacing": {2, 900}})
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            def make(size, seen):
                folder = Path(tmp) / str(size)
                dt.export(rows, b"", seen, set(range(len(rows))), signals, range(len(rows)),
                          folder, 42, "AA", batch=True, batch_size=size)

                def read(name):
                    with (folder / name).open(encoding="utf-8-sig", newline="") as src:
                        return list(csv.reader(src, delimiter=";"))[1:]

                return read("pilot.csv"), read("pilot-key.csv")

            seen = {0, 901}
            small, small_key = make(500, seen)
            large, large_key = make(1000, seen)
            self.assertEqual(large[:500], small)
            self.assertEqual(large_key[:500], small_key)
            self.assertEqual([x[0] for x in large], [f"AA{i:03}" for i in range(1, 1001)])
            self.assertEqual([x[0] for x in large_key], [x[0] for x in large])
            self.assertEqual(len({pos for _, pos, _ in large}), 1000)
            arms = defaultdict(set)
            for (_, pos, _), (_, group, _) in zip(large, large_key):
                arms[group].add(int(pos) - 1)
            self.assertEqual(arms["Смысл"], set(range(1, 801)))
            self.assertEqual(len(arms["Контроль"]), 200)
            self.assertTrue(arms["Контроль"].isdisjoint(set(range(901)) | seen))
            with self.assertRaises(SystemExit):
                make(750, seen)

    def test_four_digit_prefix(self):
        entry = self.batch17["U1000"]
        self.assertEqual(dt.batch_prefix("AA1000"), "AA")
        self.assertEqual(dt.choose_prefix(self.ledger), "W")
        with self.assertRaises(SystemExit):
            dt.choose_prefix([dict(entry, id="AA1000")], "AA")
        for invalid in ("U000", "U0001", "U1001", "A1B000", "1000"):
            with self.assertRaises(SystemExit):
                dt.reviewed(self.rows, [dict(entry, id=invalid)])

    def test_scan_layout(self):
        # Сигналы не блокируют выпуск. Непредусмотренный вид сигнала означает изменение протокола.
        sample = [["1", "", "", "LINE", "«А»."], ["2", "", "", "LINE", "«Б»."],
                  ["3", "", "", "LINE", "В-"], ["4", "", "", "LINE", ""]]
        self.assertEqual(dt.quick(sample, {1}, normalise), Counter({"speech_end": 1, "break": 1}))
        self.assertEqual(dt.quick(sample, {0, 1, 2}, normalise), Counter())
        hits = dt.quick(self.rows, self.seen, normalise)
        self.assertLessEqual(set(hits), {"break", "spacing", "speech_end", "nested"})
        self.assertEqual(list(dt.typography("«А».", normalise)), ["speech_end"])
        self.assertEqual(list(dt.typography("Это «А».", normalise)), [])
        self.assertEqual(list(dt.typography("«А.»", normalise)), [])
        self.assertIn("break", dt.typography("А-", normalise))
        self.assertIn("nested", dt.typography("«А", normalise))
        self.assertIn("spacing", dt.typography("А  Б", normalise))

    def test_marker_families(self):
        # Для правил отбора достаточно предсказуемого разбора на искусственных примерах.
        def parse(word):
            tag = SimpleNamespace(POS="VERB" if word in ("был", "иди") else "NPRO",
                                  mood="impr" if word == "иди" else None,
                                  gender="masc" if word == "был" else None,
                                  case="nomn", tense="past", person=None)
            return [SimpleNamespace(tag=tag, normal_form=word)]

        rows = [["1", "", "", "LINE", "Она был."], ["2", "", "", "CHOICE", "(Иди)"],
                ["3", "", "", "LINE", "Не А."], ["4", "", "", "LINE", "«А»."]]
        original = io.StringIO()
        csv.writer(original).writerows([["K", "", "", "", "RU"], *rows[:2],
                                        [*rows[2][:-1], "А."], rows[3]])
        signals, _ = dt.detect(rows, original.getvalue().encode(), set(range(4)),
                               SimpleNamespace(parse=parse), normalise)
        for i, marker in enumerate(("third_mismatch", "action_imp", "neg_short", "speech_end")):
            self.assertIn(i, signals[marker])

    def test_blind_export(self):
        rows = [[f"private-{i}", "", "", "LINE", "private"] for i in range(550)]
        universe = set(range(len(rows)))
        signals = defaultdict(set, {"spacing": set(range(220)), "volume": {1}})
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp) / "blind"
            dt.export(rows, b"", {0, 220}, universe, signals, range(550), folder, 42, "T")

            def read(name):
                with (folder / name).open(encoding="utf-8-sig", newline="") as src:
                    return list(csv.reader(src, delimiter=";"))[1:]

            sample = read("pilot.csv")
            key = read("pilot-key.csv")
            self.assertEqual(len({pos for _, pos, _ in sample}), 500)
            self.assertEqual([s[0] for s in sample], [k[0] for k in key])
            self.assertTrue(all(i == f"T{n:03}" and pos not in {"1", "221"}
                                and digest == dt.sha(rows[int(pos)-1][0])[:16]
                                for n, (i, pos, digest) in enumerate(sample, 1)))
            self.assertEqual(sum(g == "Контроль" for _, g, _ in key), 300)
            self.assertEqual(len(read("queue.csv")), 219)
            self.assertTrue(all(b"private" not in p.read_bytes() for p in folder.iterdir()))

            folder = Path(tmp) / "batch"
            signals["neg_short"].add(549)
            signals["spacing"].update(range(450))
            dt.export(rows, b"", {0, 220}, universe, signals, range(550), folder, 42, "T", batch=True)
            selected = read("pilot.csv")
            self.assertEqual(len({pos for _, pos, _ in selected}), 499)
            self.assertIn("550", {pos for _, pos, _ in selected})
            self.assertEqual(sum(g == "Контроль" for _, g, _ in read("pilot-key.csv")), 99)
            self.assertEqual(json.loads((folder / "counts.json").read_bytes())["mode"], "batch")
