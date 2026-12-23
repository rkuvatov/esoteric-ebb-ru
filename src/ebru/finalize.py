#!/usr/bin/env python
"""Build the RU folder from a corpus and the approved manual edits.

  python finalize.py --source work/corpus/struct.jsonl
  python finalize.py --install
"""
from __future__ import annotations

import argparse
import json
import os
import shutil

if __package__:
    from . import apply_manual as manual
else:
    import apply_manual as manual

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORPUS_DIR = os.path.join(ROOT, "work", "corpus")
LOC = os.path.join(os.environ.get(
    "EB_GAME_DIR",
    r"C:\Program Files (x86)\Steam\steamapps\common\Esoteric Ebb"),
    "Esoteric Ebb_Data", "StreamingAssets", "Localization")
TPL = os.path.join(LOC, "Template")
GAME_RU = os.path.join(LOC, "Russian")
BUILD_RU = manual.TRANSLATION
INDEX = manual.ROOT / "translation" / "keys.json"
CODE = "RU"

MISC_OVERRIDE = {
    "LanguageDropdown": "Русский",
    "FallbackLanguage": "EN",
    "DC": "DC",
    "dc_smallcaps": "dc",
}


def merge_corpora(out_path):
    merged = {}
    en_map = {}
    base = os.path.join(CORPUS_DIR, "corpus.jsonl")
    if os.path.exists(base):
        for line in open(base, encoding="utf-8"):
            r = json.loads(line)
            en_map[(r["file"], r["key"])] = r["en"]

    files = [f for f in os.listdir(CORPUS_DIR) if f.startswith("corpus_ru") and f.endswith(".jsonl")]
    # later files win: QA output must override raw translations
    files.sort(key=lambda f: (f.startswith("corpus_ru_q"), f))
    for fn in files:
        path = os.path.join(CORPUS_DIR, fn)
        n = 0
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if r.get("ru"):
                    key = (r["file"], r["key"])
                    merged[key] = r["ru"]
                    n += 1
        print("  %-28s +%d" % (fn, n))
    with open(out_path, "w", encoding="utf-8") as fh:
        for (f, k), v in merged.items():
            fh.write(json.dumps({"file": f, "key": k, "en": en_map.get((f, k), ""),
                                 "ru": v}, ensure_ascii=False) + "\n")
    print("merged unique strings:", len(merged))
    return merged


def load_translations(src):
    translations = {}
    with open(src, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line, object_pairs_hook=manual.unique_pairs)
            if not row["key"]:
                continue
            key = (manual.csv_name(row["file"])[:-4], row["key"])
            if key in translations:
                raise ValueError("duplicate corpus row")
            text = row["ru"]
            if text is not None and not isinstance(text, str):
                raise ValueError("invalid translation")
            translations[key] = text or ""
    if not translations:
        raise ValueError("empty corpus")
    return translations


def build(translations, out_dir):
    fixes = manual.load_fixes()
    tables = manual.read_tables(TPL, template=True)
    manual.validate_targets(fixes, tables)
    existing = manual.read_tables(out_dir)
    if existing and existing.keys() != tables.keys():
        raise ValueError("table list changed")
    index = None
    if INDEX.is_file() or not existing:
        with INDEX.open(encoding="utf-8") as fh:
            index = json.load(fh, object_pairs_hook=manual.unique_pairs)
        if index.keys() != tables.keys():
            raise ValueError("template differs from the source index")
    stats = {}
    unused = set(translations)
    for fn, rows in tables.items():
        name = fn[:-4]
        edits = fixes.get(fn, {})
        rows[0][-1] = CODE
        filled = 0
        if fn in existing and (len(rows) != len(existing[fn]) or any(
                before[:-1] != after[:-1] for before, after in zip(existing[fn], rows))):
            raise ValueError("template columns or metadata changed")
        if index is not None and [r[0] for r in rows[1:]] != [r[0] for r in index[fn]]:
            raise ValueError("template keys changed")
        for number, row in enumerate(rows[1:], 1):
            key = row[0]
            unused.discard((name, key))
            text = translations.get((name, key), "")
            if name == "MiscTexts":
                text = MISC_OVERRIDE.get(key, text)
            # Even an entry skipped by extraction or replaced by metadata
            # must keep the approved manual wording.
            row[-1] = edits.get(key, text)
            required = index is not None and index[fn][number - 1][2]
            had_text = fn in existing and existing[fn][number][-1].strip()
            if (required or had_text) and not row[-1].strip():
                raise ValueError("incomplete translation")
            filled += bool(row[-1])
        stats[name] = {"rows": len(rows) - 1, "filled": filled, "empty": len(rows) - 1 - filled}
    if unused:
        raise ValueError("corpus contains rows outside the template")
    manual.validate_targets(fixes, tables, check_text=True)
    manual.write_tables(out_dir, tables)
    return stats


def install(build_dir, game_dir):
    if os.path.isdir(game_dir):
        shutil.rmtree(game_dir)
    shutil.copytree(build_dir, game_dir)
    return game_dir


def pick_source():
    """Use the newest QA round if present, else the plain merge."""
    rounds = []
    for fn in os.listdir(CORPUS_DIR):
        if fn.startswith("corpus_ru_r") and fn.endswith(".jsonl"):
            try:
                rounds.append((int(fn[len("corpus_ru_r"):-len(".jsonl")]), fn))
            except ValueError:
                pass
    if rounds:
        rounds.sort()
        return os.path.join(CORPUS_DIR, rounds[-1][1])
    return os.path.join(CORPUS_DIR, "corpus_ru_merged.jsonl")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source")
    parser.add_argument("--merge-only", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--no-install", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.merge_only:
        merge_corpora(os.path.join(CORPUS_DIR, "corpus_ru_merged.jsonl"))
        raise SystemExit(0)

    tr = load_translations(args.source or pick_source())
    print("source strings:", len(tr))

    print("\n=== build ===")
    st = build(tr, BUILD_RU)
    tot_f = sum(v["filled"] for v in st.values())
    tot_e = sum(v["empty"] for v in st.values())
    for k, v in sorted(st.items()):
        print("  %-16s rows=%-6d ru=%-6d fallback=%d" % (k, v["rows"], v["filled"], v["empty"]))
    print("  TOTAL ru=%d fallback=%d" % (tot_f, tot_e))

    if args.install:
        print("\n=== install into game ===")
        p = install(BUILD_RU, GAME_RU)
        print("installed:", p)
