"""Manual edits and regeneration. Synthetic data only in the subprocess tests."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from ebru import apply_manual as manual
from check_local_patch import PIPELINE


class TestBindings(unittest.TestCase):
    def test_all_approved_fixes_match_shipped_text(self):
        fixes = manual.load_fixes()
        tables = manual.read_tables(manual.TRANSLATION)
        manual.validate_targets(fixes, tables, check_text=True)
        self.assertEqual(sum(map(len, fixes.values())), 41123)

    def test_invalid_manual_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixes.json"
            with patch.object(manual, "FIXES", path):
                for invalid in (
                    '[]', '{}', '{"loose":"v"}', '{"A.csv":"loose"}', '{"../A.csv":{}}',
                    '{"A.csv":{"":"v"}}', '{"A.csv":{"k":null}}', '{"A.csv":{"k":" "}}',
                    '{"A.csv":{},"A.csv":{}}', '{"A.csv":{"k":"v","k":"v"}}',
                ):
                    path.write_text(invalid, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        manual.load_fixes()

    def test_wrong_table_or_stale_text(self):
        tables = {"A.csv": [["Key", "RU"], ["a", "1"]],
                  "B.csv": [["Key", "RU"], ["b", "2"]]}
        for invalid in ({"C.csv": {}}, {"A.csv": {"b": "2"}}, {"A.csv": {"a": "2"}}):
            with self.assertRaises(ValueError):
                manual.validate_targets(invalid, tables, check_text=True)

    def test_csv_preflight_and_idempotence(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(manual, "TRANSLATION", Path(temp).resolve()):
            a, b = Path(temp) / "A.csv", Path(temp) / "B.csv"
            initial = b"Key,RU\nk,old\n,\n,\n"
            a.write_bytes(initial)
            b.write_bytes(initial)
            with self.assertRaises(ValueError):
                manual.apply_to_csv({"A.csv": {"k": "good"}, "B.csv": {"wrong": "bad"}})
            self.assertEqual(a.read_bytes(), initial)
            b.write_bytes(initial + b"k,duplicate\n")
            with self.assertRaises(ValueError):
                manual.apply_to_csv({"A.csv": {"k": "good"}})
            self.assertEqual(a.read_bytes(), initial)
            b.write_bytes(initial)
            edits = {"A.csv": {"k": "good"}}
            self.assertEqual(manual.apply_to_csv(edits), 1)
            with patch.object(manual, "write_tables", side_effect=AssertionError):
                self.assertEqual(manual.apply_to_csv(edits), 0)
            self.assertEqual(a.read_bytes(), initial.replace(b"old", b"good"))
            self.assertEqual(b.read_bytes(), initial)

    def test_interrupted_write_restores_previous_tables(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve()
            target = path / "A.csv"
            target.write_bytes(b"Key,RU\nk,old\n")
            rows = [["Key", "RU"], ["k", "new"]]
            replace = os.replace

            def interrupt(src, dst):
                if dst.name == "C.csv":
                    raise OSError("simulated failure")
                replace(src, dst)

            def stop_after_rename(src, dst):
                replace(src, dst)
                if dst.name == "B.csv":
                    raise KeyboardInterrupt

            for fault, error in ((interrupt, OSError), (stop_after_rename, KeyboardInterrupt)):
                with patch.object(manual.os, "replace", fault), self.assertRaises(error):
                    manual.write_tables(path, {"A.csv": rows, "B.csv": rows, "C.csv": rows})
                self.assertEqual(list(path.iterdir()), [target])
                self.assertEqual(target.read_bytes(), b"Key,RU\nk,old\n")

    def test_second_failure_keeps_backup_and_restores_other_tables(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "tables"
            path.mkdir()
            rows = {name: [["Key", "RU"], ["k", "new"]] for name in ("A.csv", "B.csv", "C.csv")}
            for name in rows:
                (path / name).write_bytes(b"old")
            replace = os.replace

            def interrupt(src, dst):
                if dst.name == "C.csv" or (src.parent.name == "previous" and dst.name == "B.csv"):
                    raise OSError("simulated failure")
                replace(src, dst)

            with patch.object(manual.os, "replace", interrupt), self.assertRaises(RuntimeError):
                manual.write_tables(path, rows)
            self.assertEqual((path / "A.csv").read_bytes(), b"old")
            self.assertEqual((path / "C.csv").read_bytes(), b"old")
            backups = list(path.parent.glob(".ebru-*.tmp/previous/B.csv"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b"old")


# This module replaces the entire client before the first subprocess starts.
OFFLINE = """
import json

def call_llm(model, system, user, **kwargs):
    print("SYNTHETIC_PRIVATE")
    if kwargs.get("cache_key", "").startswith("batch|"):
        return json.dumps(["Тест"] * len(json.loads(user)))
    return "[]"

def extract_json_array(text):
    return json.loads(text)

def extract_texts(text):
    return json.loads(text)

def specials(text):
    return []
"""


class TestRebuild(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        src = self.base / "src"
        self.lib = src / "ebru"
        self.lib.mkdir(parents=True)
        for name in PIPELINE:
            shutil.copyfile(ROOT / "src" / "ebru" / (name + ".py"), self.lib / (name + ".py"))
        (self.lib / "llm_client.py").write_text(OFFLINE, encoding="utf-8")
        self.fixes = src / "voice" / "manual_fixes.json"
        self.fixes.parent.mkdir()
        (src / "voice" / "bible.md").write_text("Synthetic", encoding="utf-8")
        self.fixes.write_text(json.dumps({"A.csv": {"k": "Ручной", "extra": "Ещё"}}))
        self.game = self.base / "demo"
        self.loc = self.game / "Esoteric Ebb_Data" / "StreamingAssets" / "Localization"
        for folder in ("Official", "Template", "Russian"):
            (self.loc / folder).mkdir(parents=True)
        for table in ("A.csv", "B.csv"):
            extra = "extra,\n" if table == "A.csv" else ""
            for folder in ("Official", "Template"):
                (self.loc / folder / table).write_bytes(("Key,EN\nk,Sample\n" + extra).encode())
        self.sentinel = self.loc / "Russian" / "sentinel"
        self.sentinel.write_bytes(b"untouched")
        self.dest = self.base / "translation" / "Russian"
        self.index = self.dest.parent / "keys.json"
        self.index.parent.mkdir()
        self.source = {"A.csv": [["k", "", True], ["extra", "", False]],
                       "B.csv": [["k", "", True]]}
        self.index.write_text(json.dumps(self.source))
        self.corpus = self.base / "work" / "corpus" / "struct.jsonl"
        self.corpus.parent.mkdir(parents=True)
        self.rows = [{"file": name, "key": "k", "ru": "Тест"} for name in ("A.csv", "B")]

    def invoke(self, script, *args, success=True):
        env = dict(os.environ, EB_GAME_DIR=str(self.game), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONUTF8="1", EB_WORKERS="1", EB_OUT=str(self.base / "wrong"))
        if script == "build":
            env["EB_GAME_DIR"] = str(self.base / "wrong-game")
            args = (*args, "--game-dir", str(self.game))
        run = subprocess.run([sys.executable, "-B", str(self.lib / (script + ".py")), *args],
                             cwd=self.base, capture_output=True, timeout=40, env=env)
        self.assertEqual(run.returncode == 0, success, run.stdout + run.stderr)
        self.assertNotIn(b"SYNTHETIC_PRIVATE", run.stdout + run.stderr)
        self.assertEqual(self.sentinel.read_bytes(), b"untouched")
        self.assertEqual(list(self.sentinel.parent.iterdir()), [self.sentinel])
        self.assertFalse((self.base / "wrong-game").exists())
        return run.stdout

    def write_source(self, rows):
        self.corpus.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def verify_output(self):
        self.assertEqual((self.dest / "A.csv").read_bytes(),
                         "Key,RU\nk,Ручной\nextra,Ещё\n".encode())
        self.assertEqual((self.dest / "B.csv").read_bytes(), "Key,RU\nk,Тест\n".encode())

    def test_all_stages_offline(self):
        log = self.invoke("build", "--stage", "all")
        stages = [line.split()[1] for line in log.splitlines() if line.startswith(b"=== ")]
        self.assertEqual(stages, b"corpus bulk edit address canon typography layout compact quotes qa build".split())
        self.verify_output()
        work = self.base / "work"
        self.assertTrue((work / "final_verification.txt").is_file())
        self.assertTrue((work / "corpus" / "bulk.jsonl").is_file())
        self.assertFalse((self.base / "wrong").exists())
        self.assertFalse(list(self.base.glob("*.txt")))
        checked = (work / "corpus" / "reviewed.jsonl").read_text(encoding="utf-8")
        self.assertEqual([json.loads(r)["ru"] for r in checked.splitlines()], ["Ручной", "Тест"])
        self.assertIn(b"SYNTHETIC_PRIVATE", (work / "pipeline.log").read_bytes())

    def test_quote_pass_edits_nested_quotes(self):
        before = "«Кнопка «Тест»»"
        after = "«Кнопка „Тест“»"
        row = dict(self.rows[0], en="Test", ru=before)
        folder = self.corpus.parent
        source = folder / "compact2.jsonl"
        source.write_text(json.dumps(row) + "\n", encoding="utf-8")
        self.invoke("build", "--stage", "quotes")
        self.assertEqual(json.loads(source.read_bytes())["ru"], before)
        self.assertEqual(json.loads((folder / "quotes.jsonl").read_bytes())["ru"], after)
        self.assertEqual(json.loads((folder / "chain.jsonl").read_bytes())["ru"], after)

    def test_qa_failure_stops_before_build(self):
        self.write_source(self.rows)
        self.invoke("build", "--stage", "build")
        (self.lib / "verify_final.py").write_text('raise RuntimeError("SYNTHETIC_PRIVATE")')
        log = self.invoke("build", "--stage", "all", success=False)
        self.assertIn(b"=== qa ===", log)
        self.assertNotIn(b"=== build ===", log)
        self.verify_output()

    def test_standalone_build_and_finalizer(self):
        self.write_source(self.rows)
        original = self.corpus.read_bytes()
        self.invoke("build", "--stage", "build")
        self.verify_output()
        self.invoke("finalize", "--source", str(self.corpus))
        self.verify_output()
        self.assertEqual(self.corpus.read_bytes(), original)

    def test_bad_input_preserves_both_tables(self):
        self.write_source(self.rows)
        self.invoke("build", "--stage", "build")
        for rows in ([], self.rows[:1], self.rows + [dict(self.rows[0], file="A")],
                     self.rows + [dict(self.rows[0], file="C")]):
            self.write_source(rows)
            self.invoke("build", "--stage", "build", success=False)
            self.verify_output()
        self.write_source(self.rows)
        self.fixes.write_text('{"A.csv":{"k":"x"},"B.csv":{"extra":"y"}}')
        self.invoke("build", "--stage", "build", success=False)
        self.verify_output()

    def test_partial_corpus_on_first_build(self):
        self.write_source(self.rows[:1])
        self.invoke("build", "--stage", "build", success=False)
        self.assertFalse(self.dest.exists())

    def test_unchanged_keys_do_not_allow_lost_metadata(self):
        self.write_source(self.rows)
        self.invoke("build", "--stage", "build")
        b = self.dest / "B.csv"
        before = "Key,Meta,RU\nk,keep,Тест\n".encode()
        b.write_bytes(before)
        for template in (b"Key,EN\nk,Sample\n", b"Key,Meta,EN\nk,other,Sample\n"):
            (self.loc / "Template" / "B.csv").write_bytes(template)
            self.invoke("build", "--stage", "build", success=False)
            self.assertEqual(b.read_bytes(), before)

    def test_linked_directory_cannot_install(self):
        self.write_source(self.rows)
        try:
            self.dest.symlink_to(self.sentinel.parent, target_is_directory=True)
        except OSError:
            # Standard Windows accounts may lack permission to create symlinks.
            if os.name != "nt":
                raise
            with patch.object(Path, "resolve", return_value=self.sentinel.parent):
                with self.assertRaises(ValueError):
                    manual.output_path(self.dest)
            return
        self.invoke("build", "--stage", "build", success=False)
        self.dest.unlink()
        self.index.rename(self.loc / "keys.json")
        self.dest.parent.rename(self.base / "old")
        self.dest.parent.symlink_to(self.loc, target_is_directory=True)
        self.invoke("build", "--stage", "build", success=False)

    def test_abbreviated_install_flag_is_rejected(self):
        self.write_source(self.rows)
        self.invoke("build", "--stage", "build", "--inst", success=False)
        self.invoke("finalize", "--source", str(self.corpus), "--inst", success=False)
        self.assertFalse(self.dest.exists())

    def test_manual_wins_over_builtin_value(self):
        (self.loc / "Template" / "MiscTexts.csv").write_bytes(b"Key,EN\nDC,x\n")
        self.source["MiscTexts.csv"] = [["DC", "", True]]
        self.index.write_text(json.dumps(self.source))
        self.fixes.write_text('{"MiscTexts.csv":{"DC":"manual"}}')
        self.write_source(self.rows + [{"file": "MiscTexts", "key": "DC", "ru": "other"}])
        self.invoke("build", "--stage", "build")
        self.assertEqual((self.dest / "MiscTexts.csv").read_bytes(), b"Key,RU\nDC,manual\n")
