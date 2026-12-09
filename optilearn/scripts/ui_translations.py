"""Sinhala and Tamil text for the app's screens: list, check and review.

The frontend writes its text in English inside t('...'), tk('...'), tn(n, '...', '...')
and tj('...') calls (frontend/src/i18n). The Sinhala and Tamil text lives in
frontend/src/i18n/si.json and ta.json, keyed by that English.

  python scripts/ui_translations.py check         # every key translated, placeholders match
  python scripts/ui_translations.py missing       # print keys with no translation (JSON)
  python scripts/ui_translations.py export        # write review.csv for reviewers
  python scripts/ui_translations.py import FILE   # apply a reviewed CSV back to the JSON
  python scripts/ui_translations.py languages     # rebuild cldr.si.json and cldr.ta.json (needs node)

The review CSV has one row per English text, with the Sinhala, the Tamil and where the
text is used. Reviewers change the Sinhala or Tamil columns; nothing else is read back.

cldr.si.json and cldr.ta.json hold language and weekday names from the Unicode CLDR
data in Node's full ICU build. The app ships them rather than asking the browser, because
desktop Chrome has no Sinhala locale data: Intl quietly answers in English there. Month
names are not taken from CLDR: its Sinhala months are the traditional ones (දුරුතු, නවම්...)
and its Tamil ones are Indian spellings (பிப்ரவரி, அக்டோபர்), so they are in si.json and
ta.json with the names Sri Lankan schools use.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
I18N = SRC / "i18n"
LANGUAGES = ("si", "ta")
REVIEW_CSV = I18N / "review.csv"

_CALL = re.compile(r"(?<![\w.$])(t|tk|tn|tj)\(")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "'": "'", '"': '"', "`": "`", "0": "\0"}


def _read_string(src: str, i: int) -> tuple[str, int]:
    """Read a JS string literal starting at src[i] (a quote). Returns (value, index after)."""
    quote = src[i]
    i += 1
    out = []
    while i < len(src):
        ch = src[i]
        if ch == "\\":
            nxt = src[i + 1]
            if nxt == "u":
                out.append(chr(int(src[i + 2:i + 6], 16)))
                i += 6
                continue
            out.append(_ESCAPES.get(nxt, nxt))
            i += 2
            continue
        if ch == quote:
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    raise ValueError("unterminated string")


def _call_strings(src: str, start: int) -> list[str]:
    """String literals among a call's arguments, outside any {...} object or nested call.

    Ternaries inside the call count: t(ok ? 'Saved' : 'Not saved') gives both strings.
    """
    found = []
    depth = 0  # () [] {} nesting inside the argument list
    braces = 0
    i = start
    while i < len(src):
        ch = src[i]
        if ch in "'\"":
            value, i = _read_string(src, i)
            if depth == 0 and braces == 0:
                found.append(value)
            continue
        if ch == "`":
            # A template literal is never a key; skip it whole.
            j = i + 1
            while j < len(src) and src[j] != "`":
                j += 2 if src[j] == "\\" else 1
            i = j + 1
            continue
        if ch in "([":
            depth += 1
        elif ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
        elif ch in ")]":
            if depth == 0:
                return found
            depth -= 1
        i += 1
    return found


def source_keys() -> dict[str, set[str]]:
    """Every English key used in the frontend, with the files that use it."""
    keys: dict[str, set[str]] = {}
    for path in sorted(SRC.rglob("*.js*")):
        if path.parent == I18N and path.suffix == ".json":
            continue
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(SRC).as_posix()
        for match in _CALL.finditer(text):
            for key in _call_strings(text, match.end()):
                if re.search(r"[A-Za-z]{2,}", key):
                    keys.setdefault(key, set()).add(rel)
    return keys


def app_language_codes() -> list[str]:
    """The codes students and teachers can pick (app/core/languages.py), lowercased."""
    sys.path.insert(0, str(ROOT))
    from app.core.languages import LANGUAGE_NAMES

    return sorted(code.lower() for code in LANGUAGE_NAMES)


# App code -> CLDR code, where they differ.
_CLDR_CODES = {"zh": "zh-Hans", "zh-tw": "zh-Hant", "rh": "rhg"}

_CLDR_SCRIPT = r"""
const [language, codes] = [process.argv[1], JSON.parse(process.argv[2])]
const names = new Intl.DisplayNames([language], { type: 'language', fallback: 'none' })
const languages = {}
for (const [code, cldr] of codes) { const name = names.of(cldr); if (name) languages[code] = name }
// 4 January 2026 was a Sunday.
const weekday = (style) => [...Array(7)].map((_, i) => new Intl.DateTimeFormat(language + '-LK', { weekday: style }).format(new Date(2026, 0, 4 + i)))
process.stdout.write(JSON.stringify({
  source: `Unicode CLDR ${process.versions.cldr} (ICU ${process.versions.icu})`,
  languages, weekdays: weekday('long'), weekdaysShort: weekday('short'),
}))
"""


def build_cldr_names() -> None:
    codes = [[code, _CLDR_CODES.get(code, code)] for code in app_language_codes()]
    for language in LANGUAGES:
        result = subprocess.run(["node", "-e", _CLDR_SCRIPT, language, json.dumps(codes)],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        data = json.loads(result.stdout)
        missing = [code for code, _ in codes if code not in data["languages"]]
        if missing:
            raise SystemExit(f"CLDR has no {language} name for: {', '.join(missing)}")
        (I18N / f"cldr.{language}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(language: str) -> dict[str, str]:
    path = I18N / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(language: str, data: dict[str, str]) -> None:
    ordered = dict(sorted(data.items(), key=lambda kv: kv[0].lower()))
    (I18N / f"{language}.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def problems() -> list[str]:
    keys = source_keys()
    issues = []
    for language in LANGUAGES:
        data = load(language)
        for key in sorted(keys):
            value = data.get(key)
            if not value:
                issues.append(f"{language}: missing {key!r}")
            elif set(_PLACEHOLDER.findall(value)) != set(_PLACEHOLDER.findall(key)):
                issues.append(f"{language}: placeholders differ for {key!r}: {value!r}")
        for key in sorted(set(data) - set(keys)):
            issues.append(f"{language}: not used in the code {key!r}")
        cldr_path = I18N / f"cldr.{language}.json"
        cldr = json.loads(cldr_path.read_text(encoding="utf-8")) if cldr_path.exists() else {"languages": {}}
        for code in app_language_codes():
            if code not in cldr["languages"]:
                issues.append(f"{language}: no language name for {code!r} (run: ui_translations.py languages)")
    return issues


def export_csv(path: Path = REVIEW_CSV) -> None:
    keys = source_keys()
    si, ta = load("si"), load("ta")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["English", "Sinhala", "Tamil", "Where it is used", "Reviewer notes"])
        for key in sorted(keys, key=str.lower):
            writer.writerow([key, si.get(key, ""), ta.get(key, ""), ", ".join(sorted(keys[key])), ""])


def import_csv(path: Path) -> int:
    si, ta = load("si"), load("ta")
    changed = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            key = row["English"]
            for language, data, column in (("si", si, "Sinhala"), ("ta", ta, "Tamil")):
                value = (row.get(column) or "").strip()
                if not value:
                    continue
                # Spreadsheets drop edge spaces; keep the ones the English key has (" (you)").
                value = key[:len(key) - len(key.lstrip())] + value + key[len(key.rstrip()):]
                if data.get(key) != value:
                    data[key] = value
                    changed += 1
    save("si", si)
    save("ta", ta)
    return changed


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "check"
    if command == "check":
        issues = problems()
        print("\n".join(issues) or "All interface text is translated.")
        return 1 if issues else 0
    if command == "missing":
        keys = source_keys()
        missing = {lang: sorted(k for k in keys if not load(lang).get(k)) for lang in LANGUAGES}
        print(json.dumps(missing, ensure_ascii=False, indent=1))
        return 0
    if command == "export":
        export_csv()
        print(f"Wrote {REVIEW_CSV.relative_to(ROOT)}")
        return 0
    if command == "import":
        print(f"Updated {import_csv(Path(argv[2]))} translations.")
        return 0
    if command == "languages":
        build_cldr_names()
        print("Wrote " + ", ".join(f"frontend/src/i18n/cldr.{language}.json" for language in LANGUAGES))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
