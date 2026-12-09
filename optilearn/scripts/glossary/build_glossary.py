"""Build OptiLearn's Sinhala and Tamil school glossary from the official source.

Source: the trilingual Glossaries of Technical Terms published by the Department of
Official Languages, Sri Lanka (languagesdept.gov.lk). For each English term in
school_terms_en.txt, the script searches the glossaries for the term's subject,
keeps only exact English matches, and picks the Sinhala and Tamil terms most of
those glossaries agree on. Nothing is translated or guessed here: a term the
glossaries do not contain is reported as missing.

Outputs:
  app/core/glossary/school_terms.json   used by the app
  scripts/glossary/review.csv            for native speakers to review

Usage (from optilearn/):
  python scripts/glossary/build_glossary.py            # fetch (cached) and build
  python scripts/glossary/build_glossary.py --offline  # rebuild from the cache only
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TERMS_FILE = HERE / "school_terms_en.txt"
CACHE_DIR = HERE / ".cache"
OUT_JSON = ROOT / "app" / "core" / "glossary" / "school_terms.json"
OUT_CSV = HERE / "review.csv"

BASE = "http://www.languagesdept.gov.lk/web/index.php"
SOURCE_NAME = "Department of Official Languages, Sri Lanka: Glossaries of Technical Terms"
USER_AGENT = "Mozilla/5.0 (compatible; glossary-lookup)"
DELAY_SECONDS = 1.5
# The search matches substrings, alphabetically: a short word such as "ion" matches
# hundreds of terms before reaching "i", so allow enough pages to get there.
MAX_PAGES = 20
PAGE_SIZE = 50

# Department of Official Languages glossary category ids, most relevant first.
CATEGORIES = {
    "biology": [(2, "Zoology"), (14, "Botany"), (76, "Physiology & Biochemistry"), (23, "Education")],
    "chemistry": [(10, "Chemistry"), (23, "Education")],
    "physics": [(28, "Physics"), (23, "Education")],
    "earth_science": [(105, "Geography"), (91, "Environmental Science"), (32, "Geology")],
    "mathematics": [(27, "Mathematics"), (57, "Statistics"), (23, "Education")],
    "health": [(71, "Public Health"), (43, "Nursing"), (23, "Education")],
    "ict": [(20, "Information Technology"), (23, "Education")],
}
# Searched only when a subject's own glossaries lack the term. The online Mathematics
# glossary, for example, is university level and has no "angle" or "triangle".
# Entries found here are marked so reviewers can check the meaning fits school use.
FALLBACK_CATEGORIES = {
    "biology": [(79, "Genetics"), (21, "Molecular Biology"), (88, "Bacteriology"), (71, "Public Health"),
                (43, "Nursing"), (9, "Agriculture"), (94, "Veterinary Physiology"), (91, "Environmental Science")],
    "chemistry": [(90, "Chemical Engineering"), (28, "Physics"), (68, "Pharmacology"), (32, "Geology"),
                  (9, "Agriculture"), (91, "Environmental Science")],
    "physics": [(77, "Electrical Engineering"), (40, "Civil and Mechanical Engineering"), (10, "Chemistry"),
                (105, "Geography"), (91, "Environmental Science")],
    "earth_science": [(28, "Physics"), (9, "Agriculture"), (71, "Public Health"), (74, "Surveying"),
                      (23, "Education")],
    "mathematics": [(74, "Surveying"), (40, "Civil and Mechanical Engineering"), (28, "Physics"),
                    (34, "Economics"), (61, "Accountancy")],
    "health": [(53, "Psychology"), (76, "Physiology & Biochemistry"), (96, "Sports")],
    "ict": [(84, "Artificial Intelligence"), (31, "Communication")],
}

SINHALA = re.compile(r"[඀-෿]")
TAMIL = re.compile(r"[஀-௿]")


def read_terms() -> list[tuple[str, str]]:
    terms: list[tuple[str, str]] = []
    subject = ""
    for raw in TERMS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("## "):
            subject = line[3:].strip()
        elif line and not line.startswith("#"):
            terms.append((subject, line))
    return terms


def fetch(category_id: int, term: str, start: int, offline: bool) -> str | None:
    params = {
        "option": "com_glossary", "view": "results", "Itemid": "180", "lang": "en",
        "category_id": str(category_id), "term": term, "mode": "1",
    }
    if start:
        params["limitstart"] = str(start)
    url = f"{BASE}?{urllib.parse.urlencode(params)}"
    key = hashlib.sha1(url.encode()).hexdigest()
    cached = CACHE_DIR / f"{key}.html"
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    if offline:
        return None
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            time.sleep(DELAY_SECONDS)
            with urllib.request.urlopen(request, timeout=60) as response:
                text = response.read().decode("utf-8", errors="replace")
            CACHE_DIR.mkdir(exist_ok=True)
            cached.write_text(text, encoding="utf-8")
            return text
        except Exception as exc:  # network hiccup: back off and retry
            print(f"  retry {attempt + 1} for {term!r} in {category_id}: {exc}", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    return None


def parse_rows(page: str) -> list[dict]:
    rows = []
    for row in re.findall(r'<tr class="raws\d">(.*?)</tr>', page, re.S):
        word_id = re.search(r'data-word="(\d+)"', row)
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 6:
            rows.append({
                "id": word_id.group(1) if word_id else "",
                "en": cells[2], "si": cells[3], "ta": cells[4], "category": cells[5],
            })
    return rows


def normalise_sinhala(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("‍්", "්")  # joiner typed before the virama
    text = re.sub(r"(?<!්)‍", "", text)  # a joiner is only valid after the virama
    return re.sub(r"\s+", " ", text).strip()


def normalise_tamil(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    # Common data-entry slip: AU vowel (ஔ) typed for ஒ + ள, e.g. ஔித்தொகுப்பு.
    text = re.sub("ஔ(?=[ா-்])", "ஒள", text)
    return re.sub(r"\s+", " ", text).strip()


def alternatives(value: str, script: re.Pattern, normalise) -> list[str]:
    found = []
    for part in re.split(r"[;,]", value):
        part = normalise(part)
        part = re.sub(r"^\(.*?\)\s*|\s*\(.*?\)$", "", part).strip()  # drop "(n.)" style notes
        letters = [ch for ch in part if not ch.isspace()]
        if part and letters and sum(1 for ch in letters if script.match(ch)) >= 0.8 * len(letters):
            found.append(part)
    return found


def spelling_variants(term: str) -> list[str]:
    variants = [term]
    for a, b in (("ization", "isation"), ("yze", "yse"), ("vapor", "vapour"), ("fiber", "fibre")):
        if a in term:
            variants.append(term.replace(a, b))
    return variants


def query_words(term: str) -> list[str]:
    """What to type into the site's search for this term.

    The site finds nothing for a query with a space in it, so a phrase is searched by
    its longest word ("dioxide" finds "carbon dioxide") and filtered to exact matches.
    """
    words = []
    for variant in spelling_variants(term):
        word = max(variant.split(), key=len)
        if word not in words:
            words.append(word)
    return words


def search(categories: list[tuple[int, str]], term: str, offline: bool) -> list[dict]:
    matches = []
    seen_ids: set[str] = set()
    wanted = {v.lower() for v in spelling_variants(term)}
    for category_id, _name in categories:
        for query in query_words(term):
            for start in range(0, MAX_PAGES * PAGE_SIZE, PAGE_SIZE):
                page = fetch(category_id, query, start, offline)
                if page is None:
                    break
                rows = parse_rows(page)
                hits = [r for r in rows if r["en"].strip().lower() in wanted]
                for hit in hits:
                    if hit["id"] not in seen_ids or not hit["id"]:
                        seen_ids.add(hit["id"])
                        matches.append(hit)
                last = rows[-1]["en"].lower() if rows else ""
                if hits or len(rows) < PAGE_SIZE or last > max(wanted):
                    break  # results are alphabetical: the exact term cannot be further on
    return matches


def lookup(subject: str, term: str, offline: bool) -> tuple[list[dict], bool]:
    """Exact matches for the term, and whether they came from a related glossary."""
    matches = search(CATEGORIES[subject], term, offline)
    if matches:
        return matches, False
    return search(FALLBACK_CATEGORIES.get(subject, []), term, offline), True


def choose(matches: list[dict], field: str, script: re.Pattern, normalise) -> dict:
    votes: Counter[str] = Counter()
    sources: dict[str, set[str]] = defaultdict(set)
    first_seen: dict[str, int] = {}
    for order, row in enumerate(matches):
        for alt in alternatives(row[field], script, normalise):
            votes[alt] += 1
            sources[alt].add(row["category"].strip())
            first_seen.setdefault(alt, order)
    if not votes:
        return {"term": "", "agreement": "0/0", "alternatives": []}
    ranked = sorted(votes, key=lambda alt: (-votes[alt], first_seen[alt]))
    entries_with_value = sum(1 for row in matches if alternatives(row[field], script, normalise))
    return {
        "term": ranked[0],
        "agreement": f"{votes[ranked[0]]}/{entries_with_value}",
        "alternatives": [{"term": alt, "votes": votes[alt], "glossaries": sorted(sources[alt])} for alt in ranked],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="use cached pages only")
    args = parser.parse_args()

    entries = []
    missing = []
    terms = read_terms()
    seen: set[str] = set()
    for index, (subject, term) in enumerate(terms, 1):
        key = f"{subject}:{term.lower()}"
        if key in seen:
            continue
        seen.add(key)
        matches, related = lookup(subject, term, args.offline)
        si = choose(matches, "si", SINHALA, normalise_sinhala)
        ta = choose(matches, "ta", TAMIL, normalise_tamil)
        print(f"[{index}/{len(terms)}] {subject}: {term} -> si={si['term'] or '-'} ({si['agreement']}) "
              f"ta={ta['term'] or '-'} ({ta['agreement']}){' [related glossary]' if related and matches else ''}",
              flush=True)
        if not si["term"] and not ta["term"]:
            missing.append(f"{subject}: {term}")
            continue
        entries.append({
            "en": term,
            "subject": subject,
            "si": si["term"],
            "ta": ta["term"],
            "si_agreement": si["agreement"],
            "ta_agreement": ta["agreement"],
            "si_alternatives": si["alternatives"],
            "ta_alternatives": ta["alternatives"],
            "source_ids": sorted({m["id"] for m in matches if m["id"]}),
            "glossaries": sorted({m["category"].strip() for m in matches}),
            "related_glossary": related,
            "reviewed": False,
        })

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": SOURCE_NAME,
        "source_url": "http://www.languagesdept.gov.lk/web/index.php?option=com_glossary&view=results&Itemid=180&lang=en",
        "built": date.today().isoformat(),
        "note": "Sinhala and Tamil terms come only from the official glossaries; entries need native-speaker review.",
        "missing": missing,
        "terms": entries,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "subject", "english", "sinhala", "sinhala agreement", "other sinhala options",
            "tamil", "tamil agreement", "other tamil options", "found in glossaries",
            "check meaning (from a related glossary)", "reviewed (yes/no)", "corrected sinhala",
            "corrected tamil", "reviewer notes",
        ])
        for e in entries:
            writer.writerow([
                e["subject"], e["en"],
                e["si"], e["si_agreement"], " | ".join(a["term"] for a in e["si_alternatives"][1:]),
                e["ta"], e["ta_agreement"], " | ".join(a["term"] for a in e["ta_alternatives"][1:]),
                ", ".join(e["glossaries"]), "yes" if e["related_glossary"] else "",
                "", "", "", "",
            ])
    print(f"\n{len(entries)} terms written to {OUT_JSON}")
    print(f"{len(missing)} terms not found in the official glossaries: {missing}")


if __name__ == "__main__":
    main()
