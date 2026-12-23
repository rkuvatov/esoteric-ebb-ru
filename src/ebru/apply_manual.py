#!/usr/bin/env python
"""Apply hand edits by exact (CSV table, key) pairs. Never guess a target."""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FIXES = ROOT / "src" / "voice" / "manual_fixes.json"
TRANSLATION = ROOT / "translation" / "Russian"


def unique_pairs(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate JSON key")
    return result


def validate_schema(fixes):
    if not isinstance(fixes, dict) or not fixes:
        raise ValueError("expected manual tables")
    for name, edits in fixes.items():
        if (not isinstance(name, str) or not name.endswith(".csv") or not name[:-4]
                or any(c in name for c in "/\\:") or not isinstance(edits, dict)):
            raise ValueError("invalid manual table")
        for key, text in edits.items():
            if not (isinstance(key, str) and key.strip() and isinstance(text, str) and text.strip()):
                raise ValueError("invalid manual edit")


def load_fixes():
    with open(FIXES, encoding="utf-8") as fh:
        fixes = json.load(fh, object_pairs_hook=unique_pairs)
    validate_schema(fixes)
    return fixes


def csv_name(name):
    return name if name.endswith(".csv") else name + ".csv"


def corpus_fix_table(fixes, file_name):
    return fixes.get(csv_name(file_name), {})


def apply_to_corpus(src, dst, fixes):
    """The corpus skips empty English rows. Enforce coverage on the full CSV later."""
    validate_schema(fixes)
    with open(src, encoding="utf-8") as fh:
        rows = [json.loads(line, object_pairs_hook=unique_pairs) for line in fh]
    applied = 0
    for row in rows:
        new = corpus_fix_table(fixes, row["file"]).get(row["key"])
        if new is not None and new != row.get("ru"):
            row["ru"] = new
            applied += 1
    with open(dst, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return applied


def output_path(folder):
    path = Path(folder).absolute()
    if path.resolve() != path:
        raise ValueError("linked output directory")
    return path


def read_tables(folder, *, template=False):
    """A blank key is a separator. All other targets must be unambiguous."""
    tables = {}
    base = Path(folder) if template else output_path(folder)
    for path in sorted(base.glob("*.csv")):
        if not template and path.is_symlink():
            raise ValueError("linked output file")
        with path.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh, strict=True))
        if not rows or len(rows[0]) < 2 or (not template and rows[0][-1] != "RU"):
            raise ValueError("invalid CSV header")
        keys = set()
        for row in rows[1:]:
            if len(row) != len(rows[0]) or (row[0] and row[0] in keys):
                raise ValueError("invalid or duplicate CSV row")
            keys.add(row[0])
        tables[path.name] = rows
    return tables


def validate_targets(fixes, tables, *, check_text=False):
    validate_schema(fixes)
    for name, edits in fixes.items():
        if name not in tables:
            raise ValueError("unknown manual table")
        current = {row[0]: row[-1] for row in tables[name][1:] if row[0]}
        for key, value in edits.items():
            if key not in current:
                raise ValueError("unbound manual edit")
            if check_text and current[key] != value:
                raise ValueError("manual text differs from CSV")


def write_tables(folder, tables):
    """Finish rendering every CSV before replacing any existing file."""
    path = output_path(folder)
    path.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(dir=path.parent, prefix=".ebru-", suffix=".tmp"))
    keep_backup = False
    try:
        for name, rows in tables.items():
            with (temp / name).open("w", encoding="utf-8", newline="") as fh:
                csv.writer(fh, lineterminator="\n").writerows(rows)
        # A failed rename halfway through must not leave mixed revisions.
        backups = temp / "previous"
        backups.mkdir()
        for name in tables:
            target = path / name
            if target.is_symlink():
                raise ValueError("refusing to replace linked CSV")
            if target.exists():
                shutil.copy2(target, backups / name)
        replaced = []
        try:
            for name in tables:
                replaced.append(name)
                os.replace(temp / name, path / name)
        except BaseException:
            # A signal may arrive on either side of the OS rename.
            for name in reversed(replaced):
                try:
                    if (temp / name).exists():
                        continue
                    if (backups / name).exists():
                        os.replace(backups / name, path / name)
                    else:
                        (path / name).unlink()
                except BaseException:
                    keep_backup = True
            if keep_backup:
                raise RuntimeError("incomplete rollback, recovery folder: " + str(temp))
            raise
    finally:
        if not keep_backup:
            shutil.rmtree(temp)


def apply_to_csv(fixes):
    tables = read_tables(TRANSLATION)
    validate_targets(fixes, tables)
    changed = {}
    applied = 0
    for name, edits in fixes.items():
        rows = tables[name]
        for row in rows[1:]:
            if row[0] in edits and row[-1] != edits[row[0]]:
                row[-1] = edits[row[0]]
                changed[name] = rows
                applied += 1
    if changed:
        write_tables(TRANSLATION, changed)
    return applied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", metavar="PATH")
    args = parser.parse_args()
    if len(args.paths) not in (0, 2):
        parser.error("supply both corpus paths or neither")
    fixes = load_fixes()
    if args.paths:
        print("corpus rows rewritten:", apply_to_corpus(*args.paths, fixes))
    else:
        print("csv rows rewritten:", apply_to_csv(fixes))


if __name__ == "__main__":
    main()
