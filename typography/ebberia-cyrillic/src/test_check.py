"""Mutation tests for the shipped web and desktop files."""
from pathlib import Path
import runpy
import contextlib
import io
import bundle
from unittest.mock import patch
import unittest
from fontTools.ttLib import TTFont
from check import verify_faces

KIT = Path(__file__).resolve().parents[1]


class TestProof(unittest.TestCase):
    def setUp(self):
        self.font = TTFont(KIT / "fonts/EbbCyrillicStudy-Regular.ttf")
        self.web = TTFont(KIT / "fonts/EbbCyrillicStudy-Regular.woff2")
        self.source = TTFont(KIT / "sources/AveriaSerifLibre-Regular.ttf")
        self.addCleanup(self.font.close)
        self.addCleanup(self.web.close)
        self.addCleanup(self.source.close)

    def verify(self):
        verify_faces(self.font, self.web, self.source)

    def test_page_bytes_ignore_platform_text_translation(self):
        expected = (KIT / "index.html").read_bytes()
        with patch.object(Path, "write_text", side_effect=AssertionError), \
                patch.object(Path, "write_bytes") as save:
            runpy.run_path(str(KIT / "src/build_page.py"))
        save.assert_called_once_with(expected)
        self.assertNotIn(b"\r\n", expected)

    def test_error_on_legacy_console_is_safe(self):
        for encoding in ("ascii", "cp1252"):
            output = io.BytesIO()
            errors = io.StringIO()
            with io.TextIOWrapper(output, encoding=encoding, write_through=True) as stream:
                with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(errors):
                    with patch.object(bundle, "approved", side_effect=ValueError("PRIVATE")):
                        self.assertEqual(bundle.main([]), 1)
                self.assertEqual(output.getvalue().strip(), b"Font check 01 failed.")
                self.assertFalse(errors.getvalue())

    def test_faces_match(self):
        self.verify()

    def test_changed_outline_cannot_hide_behind_same_advance(self):
        cmap = self.web.getBestCmap()
        self.web["glyf"][cmap[ord("Ж")]] = self.web["glyf"][cmap[ord("Д")]]
        with self.assertRaises(AssertionError):
            self.verify()

    def test_changed_web_kerning(self):
        pairs = self.web["kern"].kernTables[-1].kernTable
        pairs[next(iter(pairs))] += 1
        with self.assertRaises(AssertionError):
            self.verify()

    def test_matching_edits_must_not_change_source_kerning(self):
        key = next(iter(self.source["kern"].kernTables[0].kernTable))
        for face in (self.font, self.web):
            face["kern"].kernTables[0].kernTable[key] += 1
        with self.assertRaises(AssertionError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
