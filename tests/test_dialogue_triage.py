"""Анонимная регрессия для локальной сборки. Текст реплик в отчёт не попадает."""
import contextlib
import csv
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
        cls.study = [r for r in cls.ledger if r["id"].startswith("S")]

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
        self.assertEqual(len(self.seen), 1962)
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
