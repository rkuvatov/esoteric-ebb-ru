#!/usr/bin/env python3
"""Verify the approved font kit offline. Optionally publish a local ZIP atomically."""
import hashlib
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import zipfile

KIT = Path(__file__).resolve().parents[1]
IN_REPO = (KIT.parent.parent / 'scripts/patch-manifest.json').is_file()
DIST = (KIT.parent.parent if IN_REPO else KIT) / 'dist'
ARCHIVE = 'ebberia-cyrillic-study-02.zip'


def approved():
    manifest = (KIT / 'SHA256SUMS').read_bytes()
    data = {}
    for line in manifest.decode('utf-8').splitlines():
        expected, name = line.split('  ', 1)
        p = KIT / name
        if (p.resolve() != p or not p.is_relative_to(KIT) or name in data or '\\' in name
                or Path(name).is_absolute() or name != Path(name).as_posix() or name == 'SHA256SUMS'):
            raise ValueError
        data[name] = p.read_bytes()
        if hashlib.sha256(data[name]).hexdigest() != expected:
            raise ValueError
    required = {'src/check.py', 'src/test_check.py', 'src/build_font.py', 'src/build_page.py',
                'src/bundle.py', 'index.html', 'preview.png', 'README.md',
                'licenses/Averia-OFL.txt', 'licenses/EBGaramond-OFL.txt', 'licenses/Study-OFL.txt',
                'src/test_page.cjs', 'requirements.txt', 'fonts/EbbCyrillicStudy-Regular.ttf',
                'fonts/EbbCyrillicStudy-Regular.woff2', 'fonts/EBGaramond-Regular.woff2'}
    if not required <= data.keys():
        raise ValueError
    data['SHA256SUMS'] = manifest
    return data


def write_archive(files):
    if DIST.is_symlink() or (DIST / ARCHIVE).is_symlink():
        raise ValueError
    DIST.mkdir(exist_ok=True)
    fd, filename = tempfile.mkstemp(dir=DIST, suffix='.tmp')
    target = Path(filename)
    try:
        os.close(fd)
        expected = {'ebberia-cyrillic/' + k: v for k, v in sorted(files.items())}
        with zipfile.ZipFile(target, 'w') as bundle:
            for name, blob in expected.items():
                entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                bundle.writestr(entry, blob, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(target) as bundle:
            if bundle.namelist() != list(expected) or any(
                    bundle.read(name) != blob for name, blob in expected.items()):
                raise ValueError
        if approved() != files:
            raise ValueError
        os.replace(target, DIST / ARCHIVE)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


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


def main(args):
    stage = 0
    try:
        if args not in ([], ['--pack']):
            raise ValueError
        stage = 1
        files = approved()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, blob in files.items():
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(blob)
            stage = 2
            # Rebuild from source without relying on the previous generated files.
            commands = [['src/test_check.py'], ['src/build_font.py'], ['src/build_page.py']]
            corpus = KIT.parent.parent / 'translation' / 'Russian'
            if IN_REPO and not corpus.is_dir():
                raise ValueError
            commands.append(['src/check.py'] + ([str(corpus)] if IN_REPO else []))
            for command in commands:
                subprocess.run([sys.executable, '-B', *command], cwd=temp,
                               capture_output=True, timeout=180, check=True)
            stage = 3
            if any((root / k).read_bytes() != blob for k, blob in files.items()):
                raise ValueError
        if args:
            stage = 4
            write_archive(files)
        status(f"Проверка шрифта пройдена. Файлов проверено — {len(files)}.",
               f"Font OK ({len(files)}).")
        return 0
    except (Exception, KeyboardInterrupt):
        status(f"Проверка шрифта {stage:02} не пройдена.", f"Font check {stage:02} failed.")
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
