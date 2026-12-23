"""Read the shipped Russian tables and editorial overrides without modifying them."""

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    tables = {}
    for path in sorted((ROOT / "translation/Russian").glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or reader.fieldnames[-1] != "RU":
                raise ValueError(f"{path.name}: отсутствует последний столбец RU")
            key = reader.fieldnames[0]
            tables[path.name] = [(row[key], row) for row in reader]
    manual = json.loads((ROOT / "src/voice/manual_fixes.json").read_text(encoding="utf-8"))
    return tables, manual


def show_rows(tables, manual, key, term, context):
    counts = Counter()
    for name, rows in tables.items():
        fixes = manual.get(name, {})
        for i, (row_key, row) in enumerate(rows):
            if key is not None:
                if key != row_key:
                    continue
            elif term.casefold() not in row["RU"].casefold():
                continue
            counts[name] += 1
            for j in range(max(0, i - context), min(len(rows), i + context + 1)):
                k, item = rows[j]
                mark = ">" if j == i else " "
                status = ""
                if k in fixes:
                    status = " [JSON = CSV]" if fixes[k] == item["RU"] else " [JSON != CSV]"
                role = " ".join(item.get(field, "") for field in ("Speaker", "Type")).strip()
                value = json.dumps(item["RU"], ensure_ascii=False).replace("\u200b", r"\u200b")
                print(f"{mark} {name} {k} {role}{status} {value}")
    print(f"Совпадений: {sum(counts.values())}", dict(counts))
    return bool(counts)


def summary(tables, manual):
    dialogs = tables["Dialogs.csv"]
    print(f"Таблиц: {len(tables)}, записей: {sum(map(len, tables.values()))}")
    print(f"Dialogs.csv: {len(dialogs)}", dict(Counter(r["Type"] for _, r in dialogs)))
    # These are labels in system descriptions. Player choices can use other forms.
    names = {r["RU"].casefold() for k, r in tables["Feats.csv"]
             if k.startswith("FEAT_") and not k.endswith("_DESC")}
    labels = []
    for key, row in dialogs:
        if row["Area"] == "Q" and row["Speaker"] == "SystemText":
            label, sep, _ = re.sub(r"<[^>]*>", "", row["RU"]).partition(" — ")
            if sep:
                labels.append((key, label))
    missing = [(k, label) for k, label in labels if label.casefold() not in names]
    print(f"Названий вне списка Feats.csv: {len(missing)} из {len(labels)} описаний")
    for key, label in missing:
        print(f"  {key}  {label}")

    counts = Counter()
    for name, fixes in manual.items():
        if name not in tables or not isinstance(fixes, dict):
            counts["вне таблиц"] += 1
            print(f"  Неизвестный раздел JSON: {name}")
            continue
        texts = {k: row["RU"] for k, row in tables[name] if k}
        for key, value in fixes.items():
            if key not in texts:
                issue = "нет ключа"
            elif value != texts[key]:
                issue = "тексты различаются"
            else:
                counts["совпадают"] += 1
                continue
            counts[issue] += 1
            print(f"  {name} {key}  {issue}")
    print("Сверка manual_fixes.json с CSV:", dict(counts))


def main():
    parser = argparse.ArgumentParser(description="Сверка текстов Esoteric Ebb RU без записи.")
    search = parser.add_mutually_exclusive_group()
    search.add_argument("--key", help="точный ключ во всех CSV")
    search.add_argument("--term", help="подстрока в RU без учёта регистра")
    parser.add_argument("--context", type=int, default=0, help="число соседних записей с каждой стороны")
    args = parser.parse_args()
    if args.key == "" or args.term == "":
        parser.error("Нужна непустая строка поиска")
    if args.context < 0 or (args.context and not (args.key or args.term)):
        parser.error("Контекст задаётся неотрицательным числом вместе с --key или --term")
    tables, manual = load()
    if args.key or args.term:
        if not show_rows(tables, manual, args.key, args.term, args.context):
            raise SystemExit(1)
    else:
        summary(tables, manual)


if __name__ == "__main__":
    main()
