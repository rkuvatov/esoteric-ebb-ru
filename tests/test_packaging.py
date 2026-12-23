"""Exercise the actual packaging code with a synthetic, isolated repository."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_local_patch as checker

FAKE = """import unittest
class Example(unittest.TestCase):
    def test_baseline(self):
        print('PRIVATE SAMPLE')
"""
ADDITIONAL = """import unittest
class Extra(unittest.TestCase):
    def test_extra(self):
        self.assertTrue(True)
"""


class TestPackaging(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        files = {path: b"{}" for path in checker.DATA}
        files.update({f"{checker.TABLES}/{i:02}.csv": b"Key,A,B,C,RU\n1,a,b,c,ok\n"
                      for i in range(12)})
        self.table = self.root / checker.TABLES / "00.csv"
        self.plan = {
            "version": "0.0.1",
            "required_tests": ["test_fake.Example.test_baseline", "test_extra.Extra.test_extra"],
            "sha256": {p: hashlib.sha256(b).hexdigest() for p, b in files.items()},
        }
        files.update({path: (ROOT / path).read_bytes() for path in checker.CODE})
        files[checker.APPROVAL] = json.dumps(self.plan).encode()
        files["tests/test_fake.py"] = FAKE.encode()
        files["tests/test_extra.py"] = ADDITIONAL.encode()
        for path, data in files.items():
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        self.target = self.root / "dist/esoteric-ebb-ru-v0.0.1.zip"
        self.target.parent.mkdir()
        self.target.write_bytes(b"previous")

    def invoke(self, args=("--pack",), success=False):
        log = io.StringIO()
        with contextlib.redirect_stderr(log), contextlib.redirect_stdout(log):
            code = checker.main(list(args), self.root)
        self.assertEqual(code, 0 if success else 1)
        if not success:
            self.assertRegex(log.getvalue(), r"^(Проверки пройдены \(2\).\n)?Проверка 0[0-3] не пройдена\.\n$")
        if not success or not args:
            self.assertEqual(self.target.read_bytes(), b"previous")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        return log.getvalue()

    def test_repeatable_archive_and_contents(self):
        self.assertEqual(self.invoke(success=True),
                         "Проверки пройдены (2).\nАрхив проверен (12 таблиц).\n")
        first = self.target.read_bytes()
        with zipfile.ZipFile(self.target) as z:
            self.assertEqual(z.namelist(), [f"Russian/{i:02}.csv" for i in range(12)])
            for name in z.namelist():
                self.assertEqual(z.read(name), (self.root / "translation" / name).read_bytes())
        self.invoke(success=True)
        self.assertEqual(self.target.read_bytes(), first)

    def test_success_only_shows_count(self):
        self.assertEqual(self.invoke([], True), "Проверки пройдены (2).\n")

    def test_failure_does_not_expose_details(self):
        (self.root / "tests/test_fake.py").write_text(
            FAKE + "        raise ValueError('PRIVATE KEY')\n", encoding="utf-8")
        self.assertEqual(self.invoke(), "Проверка 02 не пройдена.\n")
        self.invoke(["PRIVATE KEY"])

    def test_unapproved_or_malformed_tables(self):
        original = self.table.read_bytes()
        for content in [b"", b"Key,A,B,C,RU\n1,ok\n", original + b"2,a,b,c,extra\n",
                        original.replace(b"ok", b"unreviewed")]:
            self.table.write_bytes(content)
            self.invoke()
        self.table.write_bytes(original)
        self.table.with_suffix(".missing").write_bytes(original)
        self.table.unlink()
        self.invoke()

    def test_matching_unapproved_edits_and_standalone_override(self):
        (self.root / "src/voice/manual_fixes.json").write_text('{"00.csv":{"1":"other"}}')
        self.invoke()
        self.table.write_bytes(self.table.read_bytes().replace(b"ok", b"other"))
        self.invoke()

    def test_missing_suite_or_skipped_required_test(self):
        extra = self.root / "tests/test_extra.py"
        extra.unlink()
        self.invoke()
        extra.write_text(ADDITIONAL.replace("self.assertTrue(True)", "self.skipTest('unused')"))
        self.invoke()
        extra.write_text(ADDITIONAL.replace("test_extra", "test_other"))
        self.invoke()

    def test_snapshot_and_source_changes(self):
        fake = self.root / "tests/test_fake.py"
        fake.write_text(FAKE + "        from pathlib import Path\n"
                       "        Path('translation/Russian/00.csv').write_bytes(b'')\n")
        self.invoke()
        self.assertTrue(self.table.stat().st_size)
        fake.write_text(FAKE)
        original_check = checker.check

        def edit_after_tests(files, required):
            n = original_check(files, required)
            self.table.write_bytes(b"")
            return n

        with patch.object(checker, "check", side_effect=edit_after_tests):
            self.assertIn("03", self.invoke())

    def test_broken_zip_or_replace_keeps_old_archive(self):
        with patch.object(zipfile.ZipFile, "read", return_value=b"damaged"):
            self.assertIn("03", self.invoke())
        with patch.object(checker.os, "replace", side_effect=OSError("PRIVATE ERROR")):
            self.assertIn("03", self.invoke())

    def test_no_cleanup_can_reverse_success_after_commit(self):
        real_exit = tempfile.TemporaryDirectory.__exit__

        def fail_after_commit(manager, *args):
            result = real_exit(manager, *args)
            if self.target.read_bytes() != b"previous":
                raise OSError("PRIVATE CLEANUP ERROR")
            return result

        with patch.object(tempfile.TemporaryDirectory, "__exit__", fail_after_commit):
            self.invoke(success=True)
        self.assertTrue(zipfile.is_zipfile(self.target))

    def test_extra_table_and_symlink(self):
        extra = self.table.with_name("13.csv")
        shutil.copyfile(self.table, extra)
        self.invoke()
        self.table.unlink()
        extra.rename(self.table.with_suffix(".saved"))
        try:
            self.table.symlink_to(self.table.with_suffix(".saved"))
        except OSError:
            # Some Windows configurations disallow symlinks.
            return
        self.invoke()

    def test_error_on_legacy_console_is_safe(self):
        for encoding in ("ascii", "cp1252"):
            output = io.BytesIO()
            errors = io.StringIO()
            with io.TextIOWrapper(output, encoding=encoding, write_through=True) as stream:
                with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(errors):
                    with patch.object(checker, "approval", side_effect=ValueError("PRIVATE")):
                        self.assertEqual(checker.main([]), 1)
                self.assertEqual(output.getvalue().strip(), b"Check 01 failed.")
                self.assertFalse(errors.getvalue())

    def test_workflows_and_release_gate(self):
        with patch.dict(os.environ, GITHUB_REF_NAME="v0.0.1"):
            self.invoke(["--release"])
            notes = self.root / "docs/releases/v0.0.1.md"
            notes.parent.mkdir(parents=True)
            notes.write_text("Test")
            self.invoke(["--release"], True)
        self.target.write_bytes(b"previous")
        with patch.dict(os.environ, GITHUB_REF_NAME="v1.0.0"):
            self.invoke(["--release"])
