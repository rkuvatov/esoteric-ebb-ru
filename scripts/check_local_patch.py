#!/usr/bin/env python3
"""Check or package a reviewed translation. Public output contains no game text."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
APPROVAL = "scripts/patch-manifest.json"
TABLES = "translation/Russian"
DATA = {"translation/keys.json", "src/voice/glossary.json", "src/voice/manual_fixes.json",
        "tests/allowed_latin.json", "tests/patch_01.json", "tests/dialogue_review.csv"}
# The integration test supplies its own offline client and synthetic voice data.
PIPELINE = (
    "__init__", "apply_manual", "build", "extract_corpus", "run_translation",
    "literary_pass", "unify_address", "canonicalise", "typo_normalise", "fix_layout",
    "compact_ui", "fix_quotes", "fix_quote_chain", "qa_check", "struct_qa",
    "verify_final", "finalize",
)
CODE = {"scripts/check_local_patch.py", "scripts/dialogue_triage.py"} | {f"src/ebru/{name}.py" for name in PIPELINE}


def require(condition):
    if not condition:
        raise ValueError


def read(root, rel):
    path = root / rel
    require(path.is_file() and path.resolve() == path)
    return path.read_bytes()


def approval(root):
    plan = json.loads(read(root, APPROVAL))
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z]+\.[0-9]+)?", plan["version"]))
    required = plan["required_tests"]
    require(required and len(required) == len(set(required)))
    return plan


def snapshot(root, plan):
    """The reviewed manifest is an input. A build must never bless its own input."""
    folder = root / TABLES
    paths = {f"{TABLES}/{p.name}" for p in folder.iterdir() if p.suffix.lower() == ".csv"}
    require(len(paths) == 12 and paths | DATA == set(plan["sha256"]))
    tests = {str(p.relative_to(root).as_posix()) for p in (root / "tests").glob("test_*.py")}
    files = {rel: read(root, rel) for rel in sorted(paths | DATA | CODE | tests | {APPROVAL})}
    require(json.loads(files[APPROVAL]) == plan)
    for name, digest in plan["sha256"].items():
        require(hashlib.sha256(files[name]).hexdigest() == digest)
    return files


def run_suite():
    """Only invoked inside the isolated copy. stdout and stderr stay private."""
    class Inventory(unittest.TestResult):
        def startTest(self, test):
            super().startTest(test)
            executed.append(test.id())

    executed = []
    tests = unittest.defaultTestLoader.discover("tests")
    outcome = Inventory()
    tests.run(outcome)
    require(outcome.wasSuccessful() and not outcome.skipped and not outcome.expectedFailures)
    require(outcome.testsRun == len(executed))
    Path("passed.json").write_text(json.dumps(executed), encoding="utf-8")


def check(files, required):
    with tempfile.TemporaryDirectory() as temp:
        sandbox = Path(temp)
        for rel, content in files.items():
            dest = sandbox / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        # Read test IDs from a separate file. Console output can include arbitrary
        # assertion messages, game text or even a misleading success footer.
        code = ("import sys; sys.path.insert(0,'scripts'); "
                "from check_local_patch import run_suite; run_suite()")
        subprocess.run([sys.executable, "-I", "-B", "-c", code], cwd=sandbox,
                       capture_output=True, timeout=180, check=True)
        passed = json.loads((sandbox / "passed.json").read_bytes())
        require(len(set(passed)) == len(passed) and set(required) <= set(passed))
        require(all((sandbox / rel).read_bytes() == data for rel, data in files.items()))
        return len(passed)


def package(root, plan, files):
    output = root / "dist"
    require(output.resolve() == output)
    output.mkdir(exist_ok=True)
    target = output / ("esoteric-ebb-ru-v" + plan["version"] + ".zip")
    require(not target.is_symlink())
    # These are the exact bytes that passed validation, never a new glob of CSVs.
    content = {"Russian/" + Path(n).name: b for n, b in files.items()
               if n.startswith(TABLES + "/")}
    require(len(content) == 12)
    # No directory finalizer may turn a successful replacement into a failure.
    fd, filename = tempfile.mkstemp(dir=output, suffix=".tmp")
    path = Path(filename)
    try:
        os.close(fd)
        with zipfile.ZipFile(path, "w") as z:
            for name in sorted(content):
                entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                z.writestr(entry, content[name], compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(path) as z:
            require(z.namelist() == sorted(content))
            for name, data in content.items():
                require(z.read(name) == data)
        # Reject a concurrent edit. Even a later edit cannot alter the sealed ZIP.
        require(snapshot(root, plan) == files)
        os.replace(path, target)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return len(content)


def status(message, ascii_message):
    # A legacy console must not print an exception chain containing source text.
    try:
        try:
            print(message, flush=True)
        except UnicodeError:
            print(ascii_message, flush=True)
    except (OSError, ValueError):
        # A closed output stream cannot undo an already committed archive.
        pass


def main(args, root=ROOT):
    stage = 0
    try:
        require(args in ([], ["--pack"], ["--release"]))
        root = root.resolve()
        stage = 1
        plan = approval(root)
        if args == ["--release"]:
            tag = "v" + plan["version"]
            require(os.environ.get("GITHUB_REF_NAME") == tag)
            require((root / "docs" / "releases" / (tag + ".md")).is_file())
        files = snapshot(root, plan)
        stage = 2
        count = check(files, plan["required_tests"])
        status(f"Проверки пройдены ({count}).", f"Tests OK ({count}).")
        if args:
            stage = 3
            total = package(root, plan, files)
            status(f"Архив проверен ({total} таблиц).", f"Archive OK ({total}).")
        return 0
    except (Exception, KeyboardInterrupt):
        status(f"Проверка {stage:02} не пройдена.", f"Check {stage:02} failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
