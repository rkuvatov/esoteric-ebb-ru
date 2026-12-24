"""Локальная сортировка диалогов. См. BUILD_RU.md. Файлы перевода доступны только для чтения."""
import argparse
import csv
import functools
import hashlib
import io
import itertools
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = "translation/Russian/Dialogs.csv"
LEDGER = "tests/dialogue_review.csv"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def read_table(payload):
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
    next(reader)
    return list(reader)


def plain(s):
    return re.sub("<[^>]+>", "", s)


def group(row):
    return re.sub(r"_\d+$", "", row[0])


def words(s):
    return re.findall('[а-яёА-ЯЁ]+', s.lower())


def negate(w):
    negative = {'не', 'ни', 'нет', 'нельзя', 'никогда', 'никто', 'ничего',
                'никому', 'ничуть', 'невозможно', 'без', 'отказаться'}
    return Counter(x for x in w if x in negative)


def role(w):
    return tuple((x for x in w if x in {'ей', 'ему', 'мне', 'тебе', 'им', 'нам', 'вам', 'себе'}))


def sex(p):
    if (p.tag.POS in ('VERB', 'PRTS', 'ADJS', 'ADJF') and p.tag.gender in ('masc', 'femn')
            and (p.tag.POS != 'ADJF' or p.tag.case == 'nomn')):
        return p.tag.gender[0]


def neg_first(w):
    return any((x in w for x in ('не', 'нет', 'нельзя', 'ни')))


# Преобладающий род служит только сигналом. Совпадения не следует исправлять автоматически.
def dominant(c, n=2):
    if not c:
        return None
    g, k = c.most_common(1)[0]
    if k >= n and k >= sum(c.values()) * 0.72:
        return g

labels = [
    ('Смысл', 'neg_short condition parallel recipient collapse volume close_choice'),
    ('Согласование', 'gender_self gender_other third_mismatch player_form hidden_conflict'),
    ('Действие', 'action_imp action_pres'),
    ('Оформление', 'speech_end spacing break nested'),
]


def typography(raw, normalise):
    s = plain(raw)
    if raw != normalise(raw):
        if s.startswith('«') and s.endswith('».') and (s.count('«') == 1) or re.search(':\\s*«[^«»]+»\\.$', s):
            yield 'speech_end'
        elif not s.endswith('».'):
            yield 'spacing'
    if re.search('[А-Яа-яЁё][-–](?=[ \\t…»!?.,;:\\n]|$)', s):
        yield 'break'
    if s.count('«') != s.count('»') or s.count('„') != s.count('“') or re.search('„[^“]*«[^»]+»[^“]*“', s):
        yield 'nested'


def batch_prefix(identifier):
    return identifier.rstrip("0123456789")


def reviewed(rows, ledger):
    """Позиции отсчитываются от единицы без заголовка. При сдвиге не пропускаем чужую строку."""
    seen, keys = set(), set()
    for entry in ledger:
        i = int(entry["position"]) - 1
        require(0 <= i < len(rows) and rows[i][-1].strip() and i not in seen,
                "Неверная или повторная позиция вычитки.")
        require(re.fullmatch("[A-Z]{1,2}(?:(?!000)[0-9]{3}|1000)", entry["id"]) and entry["id"] not in keys
                and entry["status"] in {"edited", "pending_source", "kept"},
                "Проверьте номера и решения редактора.")
        require(sha(json.dumps(rows[i], ensure_ascii=False)) == entry["row_sha256"],
                "Данные вычитки и таблица разошлись. Проверьте версии перед подсчётом.")
        seen.add(i)
        keys.add(entry["id"])
    return seen


def load(repo):
    data = (repo / TABLE).read_bytes()
    rows = read_table(data)
    require(rows and all(len(r) == 5 for r in rows) and len({r[0] for r in rows}) == len(rows),
            "Нарушена структура таблицы.")
    book = (repo / LEDGER).read_bytes()
    approved = json.loads((repo / "scripts/patch-manifest.json").read_bytes())["sha256"]
    require(all(hashlib.sha256(raw).hexdigest() == approved[name]
                for name, raw in ((LEDGER, book), (TABLE, data))),
            "Версия таблицы или журнала не совпадает с манифестом.")
    ledger = list(csv.DictReader(io.StringIO(book.decode("utf-8"), newline="")))
    return rows, data, ledger, reviewed(rows, ledger)


def quick(rows, seen, normalise):
    # Отдельный проход без Git и словарей нужен для изолированной сборки.
    candidates = Counter()
    for i, row in enumerate(rows):
        if i not in seen and row[-1].strip():
            candidates.update(typography(row[-1], normalise))
    return candidates


def summarise(records):
    counts = defaultdict(Counter)
    for r in records:
        group = r["group"]
        signals = set(r["signals"].split())
        matches = [name for name, codes in labels if signals.intersection(codes.split())]
        require(group == (matches[0] if matches else "Контроль")
                and signals <= {c for _, codes in labels for c in codes.split()},
                "Группа не совпадает с признаками.")
        require(r["status"] in {"edited", "pending_source", "kept"}, "Нет решения.")
        counts[group][r["status"]] += 1
    return counts


def detect(rows, old_data, U, morph, normalise):
    def choice(i):
        return rows[i][3] == "CHOICE"

    def text(i):
        return plain(rows[i][-1])

    previous = read_table(old_data)
    early_by_key = {r[0]: r[-1] for r in previous}
    require(len(early_by_key) == len(previous), "Проверьте ключи ранней русской версии.")
    require(all(r[0] in early_by_key for r in rows), "Изменилась версия таблиц. Нужна новая базовая сверка.")
    early = [early_by_key[r[0]] for r in rows]

    @functools.lru_cache(None)
    def mt(w):
        return morph.parse(w)[0]

    def typed(s):
        return [(w, p, sex(p)) for w in words(s) for p in (mt(w),)]

    def phrase(s):
        for m in re.finditer('«([^«»]*)»', s):
            for frag in re.split('[.,…!?:;\\n—]+', m[1]):
                t = typed(frag)
                if t:
                    yield t

    def candidates(parts):
        w = [w for w, p, g in parts]
        for k, (b, p, g) in enumerate(parts):
            if not g:
                continue
            subj = next((x for x in reversed(w[max(0, k - 5):k])
                         if x in ('он', 'она', 'оно', 'они', 'вы', 'я', 'ты', 'мы', 'это')), None)
            if subj is None and k + 1 < len(parts) and (w[k + 1] in ('я', 'ты')):
                subj = w[k + 1]
            if p.tag.POS == 'ADJF' and (
                    not (k > 0 and w[k - 1] in ('ты', 'я', 'такой', 'такая'))
                    or (k + 1 < len(w) and parts[k + 1][1].tag.POS == 'NOUN')):
                continue
            if subj in ('ты', 'я'):
                yield (subj, g, p.normal_form)
            if (subj is None and len(w) <= 4
                    and (p.tag.POS in ('ADJS', 'PRTS') or (p.tag.POS == 'VERB' and p.tag.tense == 'past'))
                    and not any(px.tag.POS == 'NOUN' and px.tag.case == 'nomn' for _, px, _ in parts)):
                yield ('-', g, p.normal_form)


    # Соседство ограничено непрерывной группой ключей. Порядок в файле не доказывает переход между вариантами.
    sequences = {}
    for seq_id, (_, grp) in enumerate(itertools.groupby(range(len(rows)), key=lambda i: group(rows[i]))):
        for i in grp:
            sequences[i] = seq_id

    def near(i, d):
        return [j for j in range(max(0, i - d), min(len(rows), i + d + 1))
                if i != j and sequences[j] == sequences[i] and j in U]

    signals = defaultdict(set)

    def tag(name, i):
        signals[name].add(i)

    byrole = defaultdict(Counter)
    talk = defaultdict(Counter)
    talkgrp = defaultdict(Counter)
    pron = defaultdict(Counter)
    direct = defaultdict(list)
    for i in sorted(U):
        row = rows[i]
        s = text(i)
        raw = row[-1]
        prev = plain(early[i] or '')
        c = choice(i)
        sp = row[2]
        sq = sequences[i]
        for name in typography(raw, normalise):
            tag(name, i)
        if c:
            for m in re.findall('\\(([^()]*)\\)', s):
                v = typed(m)
                if any((p.tag.POS == 'VERB' and p.tag.mood == 'impr' for _, p, _ in v)):
                    tag('action_imp', i)
                present = any(p.tag.POS == 'VERB' and p.tag.person in {'3per', '2per'}
                              and p.tag.tense == 'pres' for _, p, _ in v)
                context = {'пусть', 'ты', 'он', 'она', 'оно', 'я', 'если', 'пока',
                           'когда', 'кто', 'что', 'нужно', 'мы', 'они'}
                if present and not any(x in context for x, _, _ in v):
                    tag('action_pres', i)
        for part0 in phrase(s):
            for atom in candidates(part0):
                subject, g, lemma = atom
                direct[i].append(atom)
                if subject == 'я':
                    talk[sp][g] += 1
                    byrole[sp, sq][g] += 1
                    if not c:
                        talkgrp[sq][g] += 1
        if not c:
            for y in re.findall('\\b(он|она)\\b', re.sub('«[^»]*»', '', s).lower()):
                pron[sp, sq]['f' if y == 'она' else 'm'] += 1
        # Ранняя русская версия помогает заметить изменения смысла, но сама может содержать ошибки.
        if prev != s:
            p = words(prev)
            w = words(s)
            x, y = sorted((len(prev.strip()), len(s.strip())))
            if neg_first(p) != neg_first(w) or negate(p) != negate(w):
                if x <= 32 or c or y >= x * 1.6:
                    tag('neg_short', i)
            condition = {'если', 'иначе', 'пока', 'лишь', 'кроме', 'только', 'попытаться', 'попробовать'}
            if c and bool(condition.intersection(p)) != bool(condition.intersection(w)):
                tag('condition', i)
            if role(p) and role(w) and (role(p) != role(w)):
                tag('recipient', i)
            if x <= 16 and y >= 2 * x and (y - x >= 7) or (y >= 3 * x and y - x >= 15):
                tag('volume', i)
            if c and len(w) <= 5 and any(
                    choice(j) and text(j) == s and plain(early[j] or '') != prev for j in near(i, 6)
            ):
                tag('collapse', i)
        for m in re.finditer('\\b(он|она|я|ты)\\b[^.?!…,:;]{1,39}', s.lower()):
            w = typed(m.group())
            if not w:
                continue
            subject = w[0][0]
            for b, p, g in w[1:]:
                if p.tag.POS in ('NPRO', 'NOUN') and p.tag.case == 'nomn':
                    break
                if p.tag.POS in ('VERB', 'PRTS', 'ADJS') and g:
                    if subject in ('он', 'она') and g != ('f' if subject == 'она' else 'm'):
                        tag('third_mismatch', i)
                    if (c and subject == 'я' or (not c and '«' not in s and (subject == 'ты'))) and g == 'f':
                        tag('player_form', i)
                    break
    for i in sorted(U):
        sq = sequences[i]
        sp = rows[i][2]
        c = choice(i)
        for sub, g, lemma in direct[i]:
            first = 'm' if c else dominant(byrole[sp, sq]) or dominant(talk[sp], 4) or dominant(pron[sp, sq], 3)
            second = dominant(talkgrp[sq]) if c else 'm'
            if c and second is None:
                near_sp = Counter((rows[j][2] for j in near(i, 6) if not choice(j) and '«' in text(j)))
                if near_sp:
                    other = near_sp.most_common(1)[0][0]
                    second = dominant(talk[other], 4) or dominant(pron[other, sq], 3)
            if sub == 'я' and first and (g != first):
                tag('gender_self', i)
            if sub == 'ты' and second and (g != second):
                tag('gender_other', i)
            if sub == '-' and (c and second and (g != second) or (not c and first and (g != first) and (g != 'm'))):
                tag('hidden_conflict', i)
        # Похожие фразы той же роли могут обращаться к разным адресатам.
        if i in signals['recipient']:
            w = words(text(i))
            for j in near(i, 25):
                if choice(j) != choice(i) or rows[j][2] != sp:
                    continue
                u = words(text(j))
                if role(u) and role(w) != role(u) and min(len(w), len(u)) > 3 and (
                        w[:2] == u[:2] or len(set(u) & set(w)) >= 0.55 * max(len(w), len(u))):
                    tag('parallel', i)
                    tag('parallel', j)
        if choice(i) and len(words(text(i))) <= 4 and any((text(j) == text(i) and choice(j) for j in near(i, 3))):
            tag('close_choice', i)
    return signals, sequences


def export(rows, data, seen, U, signals, sequences, out, seed, prefix, batch=False, batch_size=500):
    require(batch_size == 500 or (batch and batch_size == 1000), "Проверьте размер рабочей партии.")
    L = U - seen
    groups = {name: set().union(*(signals[k] for k in codes.split())) & L for name, codes in labels}
    focus = set().union(*groups.values())
    control = L - focus
    reasons = {i: [name for name in groups if i in groups[name]] for i in focus}
    order = {name: pos for pos, name in enumerate(groups)}
    queue = sorted(focus, key=lambda i: (order[reasons[i][0]], sequences[i], i))
    rng = random.Random(seed)
    if batch:
        # Рабочая партия проверяет самые срочные адреса. Её нельзя смешивать со случайным аудитом.
        urgent = signals["neg_short"] | signals["condition"] | signals["recipient"]
        # При расширении уже выданные 500 номеров должны остаться за прежними адресами.
        priority = sorted(queue, key=lambda i: i not in urgent)
        selected = []
        for offset in range(0, batch_size, 500):
            start = offset // 500 * 400
            block = priority[start:start + 400]
            sample = rng.sample(sorted(control), min(100, len(control)))
            control.difference_update(sample)
            block.extend(sample)
            rng.shuffle(block)
            selected.extend(block)
    else:
        selected = rng.sample(sorted(focus), min(200, len(focus)))
        selected += rng.sample(sorted(control), min(300, len(control)))
        rng.shuffle(selected)

    def addr(i):
        return [i+1, sha(rows[i][0])[:16]]

    def classify(i):
        return [reasons[i][0] if i in reasons else 'Контроль',
                ' '.join(sorted(k for k in signals if i in signals[k]))]


    def write_csv(name, header, body):
        with (out / name).open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(header)
            writer.writerows(body)

    require(len(set(selected)) == len(selected) and set(selected) <= L, "Проверьте выборку.")
    require(len({addr(i)[1] for i in L}) == len(L), "Нужны более длинные идентификаторы.")
    out.mkdir(parents=True, mode=0o700)
    addr_names = ["Номер без заголовка", "Отпечаток ключа"]
    reason_names = ["Группа", "Признаки"]
    write_csv("queue.csv", addr_names + reason_names, (addr(i) + classify(i) for i in queue))
    write_csv("pilot.csv", ["ID"] + addr_names,
              ([f"{prefix}{j:03}"] + addr(i) for j, i in enumerate(selected, 1)))
    write_csv("pilot-key.csv", ["ID"] + reason_names,
              ([f"{prefix}{j:03}"] + classify(i) for j, i in enumerate(selected, 1)))
    totals = dict(table_sha256=hashlib.sha256(data).hexdigest(),
                  nonempty=len(U), reviewed=len(seen), remaining=len(L), flagged=len(focus),
                  pilot=len(selected), seed=seed, groups=dict(Counter(reasons[i][0] for i in queue)))
    if batch:
        totals["mode"] = "batch"
        if batch_size != 500:
            totals["batch_size"] = batch_size
    (out / "counts.json").write_text(json.dumps(totals, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Осталось", len(L), "В очереди", len(queue), "В выборке", len(selected))


def choose_prefix(ledger, requested=None):
    """Однобуквенные A–I уже заняты карточками этапа 5. После Z продолжаем с AA."""
    used = set("ABCDEFGHI") | {batch_prefix(row["id"]) for row in ledger}
    if requested is not None:
        require(re.fullmatch("[A-Z]{1,2}", requested) and requested not in used,
                "Укажите свободный префикс в --prefix.")
        return requested
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    pairs = ("".join(pair) for pair in itertools.product(letters, repeat=2))
    for prefix in itertools.chain("TUVWXYZ", pairs):
        if prefix not in used:
            return prefix
    raise SystemExit("Нет свободных префиксов.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, help="Новый каталог вне проекта для полной очереди и контроля")
    parser.add_argument("--morphology-dir", type=Path)
    parser.add_argument("--seed", type=int, default=20261224)
    parser.add_argument("--prefix", help="Одна или две свободные заглавные латинские буквы")
    parser.add_argument("--batch", action="store_true", help="Рабочая партия, по умолчанию до 400 приоритетных и 100 контрольных строк")
    parser.add_argument("--batch-size", type=int, choices=(500, 1000),
                        help="Размер рабочей партии, по умолчанию 500")
    args = parser.parse_args()
    if args.batch_size is not None and not args.batch:
        parser.error("--batch-size используется только вместе с --batch.")
    if args.batch and not args.out:
        parser.error("Для рабочей партии нужен --out.")
    repo = args.repo.resolve()
    rows, data, ledger, seen = load(repo)
    sys.path.insert(0, str(ROOT / "src/ebru"))
    from typo_normalise import normalise
    nonempty = {i for i, row in enumerate(rows) if row[-1].strip()}
    if not args.out:
        print("Проверено", len(seen), "Осталось", len(nonempty - seen))
        print("Оформление, с пересечениями", dict(quick(rows, seen, normalise)))
        for prefix in sorted({batch_prefix(r["id"]) for r in ledger if r["group"]}):
            records = (r for r in ledger if r["group"] and batch_prefix(r["id"]) == prefix)
            for group, counts in summarise(records).items():
                print(prefix, group, dict(counts))
        return
    out = args.out.resolve()
    require(not out.exists() and all(out != p and p not in out.parents for p in (ROOT, repo)),
            "Укажите новую папку за пределами проекта.")
    prefix = choose_prefix(ledger, args.prefix)
    if args.morphology_dir:
        sys.path.insert(0, str(args.morphology_dir.resolve()))
    try:
        import pymorphy3
        morph = pymorphy3.MorphAnalyzer()
    except ImportError:
        parser.error("Нужны редакционные словари. См. BUILD_RU.md.")
    try:
        early = subprocess.check_output(
            ["git", "--no-optional-locks", "show", "186afa6:" + TABLE],
            cwd=repo, stderr=subprocess.PIPE)
    except (OSError, subprocess.CalledProcessError):
        parser.error("Нужна локальная история Git с версией 186afa6.")
    markers, sequences = detect(rows, early, nonempty, morph, normalise)
    _, latest, latest_ledger, _ = load(repo)
    require(latest == data and latest_ledger == ledger, "Данные изменились во время проверки.")
    export(rows, data, seen, nonempty, markers, sequences, out, args.seed, prefix, args.batch, args.batch_size or 500)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Не удалось проверить диалоги. Проверьте таблицы, журнал и окружение по BUILD_RU.md.")
