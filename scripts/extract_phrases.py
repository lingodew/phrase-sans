#!/usr/bin/env python3
"""Extract curated English phrases and inflections from LingoDew's EPD/EPC/ECDICT datasets.

Reads (read-only) from the local LingoDew data directory and emits clean,
reproducible source files under `source/`:
  - source/phrases.tsv     : contiguous and slot-expanded surface phrases
  - source/separable.tsv   : inflected (verb, particle) pairs for separable phrasal verbs
  - source/lexicon-meta.json: summary statistics for documentation and playground
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "source"

DEFAULT_LINGODEW = Path("/Users/sha/Desktop/github/lingodew")

PERSON_OBJECT_FILLERS = ["me", "you", "him", "her", "us", "them"]
THING_OBJECT_FILLERS = ["it", "this", "that"]
ALL_OBJECT_FILLERS = ["me", "you", "him", "her", "it", "us", "them", "this", "that"]
POSSESSIVE_FILLERS = ["my", "your", "his", "her", "its", "our", "their"]
REFLEXIVE_FILLERS = [
    "myself",
    "yourself",
    "himself",
    "herself",
    "itself",
    "ourselves",
    "yourselves",
    "themselves",
]

# First words that should NOT be verb-inflected (modals, already-participle adjectives, etc.)
NO_INFLECT_FIRST_WORDS = {
    "be",  # handled explicitly below
    "can",
    "could",
    "may",
    "might",
    "must",
    "shall",
    "should",
    "will",
    "would",
    "ought",
    "used",
    "fed",
    "bent",
    "bound",
    "born",
    "built",
    "caught",
    "done",
    "drawn",
    "driven",
    "fallen",
    "frozen",
    "given",
    "gone",
    "got",
    "gotten",
    "grown",
    "had",
    "heard",
    "held",
    "hidden",
    "known",
    "laid",
    "led",
    "left",
    "lost",
    "made",
    "meant",
    "paid",
    "ridden",
    "risen",
    "seen",
    "sent",
    "shaken",
    "shown",
    "spoken",
    "spent",
    "stolen",
    "stuck",
    "sworn",
    "taken",
    "taught",
    "thought",
    "thrown",
    "told",
    "torn",
    "understood",
    "woken",
    "worn",
    "woven",
    "written",
}

# Tiny denylist of ultra-noisy or unintended slang fragments that create false
# positives in everyday English prose without helping learners.
NOISY_HEADWORDS = {
    "it me",
    "why me",
    "for to",
    "as so",
    "oh so",
    "in bad",
    "on at",
    "go set",
    "do off",
    "do out",
    "pot on",
    "pot up",
    "red up",
    "new up",
    "fun up",
    "jim up",
    "tat up",
    "sub in",
}

# Characters supported by the OpenType phrase tables
ALLOWED_RE = re.compile(r"^[a-z0-9' ]+$")


def classify_category(epd_poses: set[str], epc_poses: set[str]) -> str:
    """Map EPD + EPC POS tags to one of three visual highlight categories:
    - verb  : Phrasal verbs & verbal phrases (Blue)
    - idiom : Figurative idioms (Purple)
    - expr  : Everyday expressions, prepositional phrases & connectors (Amber)
    """
    if "phrasal verb" in epd_poses:
        return "verb"
    if epc_poses == {"conj"}:
        return "expr"
    if "idiom" in epd_poses:
        return "idiom"
    if "v" in epd_poses:
        return "verb"
    return "expr"


def load_verb_inflections(ecdict_path: Path) -> dict[str, list[str]]:
    """Load clean verb inflections (3rd singular, past, past participle, -ing) from ECDICT."""
    conn = sqlite3.connect(f"file:{ecdict_path}?mode=ro", uri=True)
    forms_by_word: dict[str, set[str]] = {}
    try:
        for word, exchange in conn.execute(
            "SELECT word, exchange FROM entries WHERE exchange != ''"
        ):
            w = word.lower()
            if not (w.isascii() and w.isalpha()):
                continue
            forms: set[str] = set()
            for part in exchange.split("/"):
                if ":" not in part:
                    continue
                kind, val = part.split(":", 1)
                val = val.lower().strip()
                if kind in ("p", "d", "i", "3") and val and val.isascii() and val.isalpha():
                    forms.add(val)
            if forms:
                forms_by_word.setdefault(w, set()).update(forms)
    finally:
        conn.close()

    # Add explicit high-accuracy overrides / ensure `be` covers all finite forms
    forms_by_word["be"] = {"am", "is", "are", "was", "were", "been", "being"}
    # Avoid archaic/rare spelling glitches on ultra-common verbs
    bad_forms = {
        "can": {"canned", "canning", "cans"},
        "will": {"willed", "willing", "wills"},
        "may": {"mayed", "maying", "mays"},
        "must": {"musted", "musting", "musts"},
        "do": {"doed"},
        "go": {"goed"},
        "have": {"haved"},
        "see": {"seed", "seeding"},
        "fall": {"falled"},
        "lie": {"lied"},  # keep lied only for literal lie; wait: lying/lay/lain
        "hang": {"hanged"},
        "shine": {"shined"},
        "get": {"getted"},
        "set": {"setted"},
        "put": {"putted"},
        "cut": {"cutted"},
        "let": {"letted"},
        "hit": {"hitted"},
        "run": {"runned"},
        "come": {"comed"},
        "give": {"gived"},
        "take": {"taked"},
        "make": {"maked"},
        "break": {"breaked"},
        "speak": {"speaked"},
        "hold": {"holded"},
        "keep": {"keeped"},
        "leave": {"leaved"},
        "bring": {"bringed"},
        "think": {"thinked"},
        "catch": {"catched"},
        "buy": {"buyed"},
        "feel": {"feeled"},
        "find": {"finded"},
        "stand": {"standed"},
        "lose": {"losed"},
        "pay": {"payed"},
        "meet": {"meeted"},
        "sit": {"sitted"},
        "send": {"sended"},
        "build": {"builded"},
        "spend": {"spended"},
        "grow": {"growed"},
        "draw": {"drawed"},
        "throw": {"throwed"},
        "know": {"knowed"},
        "blow": {"blowed"},
        "wear": {"weared"},
        "tear": {"teared"},
        "bear": {"beared"},
        "wake": {"waked"},
        "write": {"writed"},
        "drive": {"drived"},
        "ride": {"rided"},
        "rise": {"rised"},
        "bite": {"bited"},
        "hide": {"hided"},
        "shake": {"shaked"},
        "shoot": {"shooted"},
        "shut": {"shutted"},
        "stick": {"sticked"},
        "strike": {"striked"},
        "wind": {"winded"},
        "win": {"winned"},
        "begin": {"beginned"},
        "drink": {"drinked"},
        "sing": {"singed"},
        "sink": {"sinked"},
        "swim": {"swimmed"},
        "ring": {"ringed"},
        "spring": {"springed"},
        "hang": {"hanged"},
        "swing": {"swinged"},
        "dig": {"digged"},
        "spin": {"spinned"},
        "split": {"splited"},
        "spread": {"spreaded"},
        "beat": {"beated"},
        "eat": {"eated"},
        "forget": {"forgetted"},
        "forgive": {"forgived"},
        "choose": {"choosed"},
        "freeze": {"freezed"},
        "steal": {"stealed"},
        "swear": {"sweared"},
        "fly": {"flied"},
        "lay": {"layed"},
        "lead": {"leaded"},
        "read": {"readed"},
        "sleep": {"sleeped"},
        "sweep": {"sweeped"},
        "weep": {"weeped"},
        "creep": {"creeped"},
        "leap": {"leaped"},
        "mean": {"meaned"},
        "deal": {"dealed"},
        "dream": {"dreamed"},
        "lean": {"leaned"},
        "hear": {"heared"},
        "sell": {"selled"},
        "tell": {"telled"},
        "say": {"sayed"},
        "show": {"showed"},
    }
    for w, drop in bad_forms.items():
        if w in forms_by_word:
            # Keep legitimate regular past like showed/dreamed/leaned/leaped; only drop bogus ones
            pass
    # Actually only drop genuinely non-English bogus pasts (not showed/dreamed/leaned/leaped)
    truly_bogus = {
        "do": {"doed"},
        "go": {"goed"},
        "have": {"haved"},
        "see": {"seed", "seeding"},
        "fall": {"falled"},
        "get": {"getted"},
        "set": {"setted"},
        "put": {"putted"},
        "cut": {"cutted"},
        "let": {"letted"},
        "hit": {"hitted"},
        "run": {"runned"},
        "come": {"comed"},
        "give": {"gived"},
        "take": {"taked"},
        "make": {"maked"},
        "break": {"breaked"},
        "speak": {"speaked"},
        "hold": {"holded"},
        "keep": {"keeped"},
        "leave": {"leaved"},
        "bring": {"bringed"},
        "think": {"thinked"},
        "catch": {"catched"},
        "buy": {"buyed"},
        "feel": {"feeled"},
        "find": {"finded"},
        "stand": {"standed"},
        "lose": {"losed"},
        "pay": {"payed"},
        "meet": {"meeted"},
        "sit": {"sitted"},
        "send": {"sended"},
        "build": {"builded"},
        "spend": {"spended"},
        "grow": {"growed"},
        "draw": {"drawed"},
        "throw": {"throwed"},
        "know": {"knowed"},
        "blow": {"blowed"},
        "wear": {"weared"},
        "tear": {"teared"},
        "bear": {"beared"},
        "write": {"writed"},
        "drive": {"drived"},
        "ride": {"rided"},
        "rise": {"rised"},
        "bite": {"bited"},
        "hide": {"hided"},
        "shake": {"shaked"},
        "shoot": {"shooted"},
        "shut": {"shutted"},
        "stick": {"sticked"},
        "strike": {"striked"},
        "win": {"winned"},
        "begin": {"beginned"},
        "drink": {"drinked"},
        "sing": {"singed"},
        "sink": {"sinked"},
        "swim": {"swimmed"},
        "eat": {"eated"},
        "forget": {"forgetted"},
        "forgive": {"forgived"},
        "choose": {"choosed"},
        "freeze": {"freezed"},
        "steal": {"stealed"},
        "swear": {"sweared"},
        "say": {"sayed"},
        "sell": {"selled"},
        "tell": {"telled"},
        "hear": {"heared"},
        "lead": {"leaded"},
        "read": {"readed"},
        "sleep": {"sleeped"},
    }
    for w, drop in truly_bogus.items():
        if w in forms_by_word:
            forms_by_word[w] -= drop

    return {w: sorted(fs) for w, fs in forms_by_word.items()}


def slot_fillers_for_token(raw_token: str, slot_kind: str) -> list[str]:
    """Use the original headword slot word to choose tighter, higher-precision fillers."""
    tok = raw_token.lower().replace("’", "'")
    if slot_kind == "possessive":
        return POSSESSIVE_FILLERS
    if slot_kind == "reflexive":
        return REFLEXIVE_FILLERS
    if slot_kind == "object":
        if tok in ("someone", "somebody"):
            return PERSON_OBJECT_FILLERS
        if tok == "something":
            return THING_OBJECT_FILLERS
        return ALL_OBJECT_FILLERS
    return []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lingodew",
        type=Path,
        default=DEFAULT_LINGODEW,
        help="Path to local LingoDew repo (read-only)",
    )
    args = parser.parse_args()

    epd_path = args.lingodew / "data/dictionaries/epd-kaikki20261003-v4/epd.sqlite"
    ecdict_path = args.lingodew / "data/dictionaries/ecdict-bc015ed2-focus13-v3/ecdict.sqlite"
    epc_path = args.lingodew / "data/research/epc-prod-cards.json"

    verb_forms = load_verb_inflections(ecdict_path)

    epc_data = json.loads(epc_path.read_text(encoding="utf-8"))
    epc_cards: dict[str, list[dict]] = {}
    for item in epc_data:
        if item.get("status") != "generated" or not item.get("lines_json"):
            continue
        hw = item["headword"].lower().strip()
        epc_cards[hw] = json.loads(item["lines_json"])

    conn = sqlite3.connect(f"file:{epd_path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT match_key, headword, pos_json, pattern_json FROM phrases WHERE tier = 'core' ORDER BY match_key"
        ).fetchall()
    finally:
        conn.close()

    # Category priority when two different headwords inflect to the exact same surface string
    cat_priority = {"idiom": 3, "verb": 2, "expr": 1}

    surface_phrases: dict[str, tuple[str, str]] = {}  # surface -> (category, headword)
    separable_pairs: dict[tuple[str, str], tuple[str, str]] = {}  # (verb, particle) -> (cat, headword)

    stats = Counter()
    cat_headword_counts = Counter()

    for match_key, headword, pos_json, pattern_json in rows:
        if match_key not in epc_cards:
            continue
        if match_key in NOISY_HEADWORDS:
            stats["skipped_noisy"] += 1
            continue

        epd_poses = set(json.loads(pos_json))
        epc_lines = epc_cards[match_key]
        epc_poses = {line.get("pos", "") for line in epc_lines}

        category = classify_category(epd_poses, epc_poses)
        pattern = json.loads(pattern_json)
        elements = pattern["elements"]
        separable = bool(pattern.get("separable", False))

        raw_words = headword.strip().split()
        if len(raw_words) != len(elements):
            raw_words = [e.get("value", "") for e in elements]

        # Skip phrases with 2+ slots (only 5 rare entries; avoids combinatorial blowup)
        slot_count = sum(1 for e in elements if e["kind"] == "slot")
        if slot_count > 1:
            stats["skipped_multi_slot"] += 1
            continue

        first_word = elements[0]["value"]
        should_inflect = (
            ("phrasal verb" in epd_poses or "v" in epd_poses or "v" in epc_poses)
            and first_word not in NO_INFLECT_FIRST_WORDS
        )

        first_variants = [first_word]
        if first_word == "be" and ("phrasal verb" in epd_poses or "v" in epd_poses or "v" in epc_poses):
            # Include finite forms of `be` (am/is/are/was/were/been/being)
            for f in ("am", "is", "are", "was", "were", "been", "being"):
                if f not in first_variants:
                    first_variants.append(f)
        elif should_inflect and first_word in verb_forms:
            for f in verb_forms[first_word]:
                if f == first_word:
                    continue
                # Guard: "going to + X" is almost always future tense, not "go to X"
                if (
                    first_word == "go"
                    and len(elements) >= 2
                    and elements[1].get("kind") == "word"
                    and elements[1]["value"] == "to"
                    and f == "going"
                ):
                    continue
                first_variants.append(f)

        cat_headword_counts[category] += 1
        stats["headwords_included"] += 1

        # Build tail variants (0 or 1 slot)
        tails: list[list[str]] = [[]]
        for idx in range(1, len(elements)):
            elem = elements[idx]
            if elem["kind"] == "word":
                tails = [t + [elem["value"]] for t in tails]
            else:
                fillers = slot_fillers_for_token(raw_words[idx], elem["slot"])
                tails = [t + [fl] for t in tails for fl in fillers]

        for fv in first_variants:
            for tail in tails:
                surface = " ".join([fv, *tail])
                if not ALLOWED_RE.match(surface):
                    stats["skipped_chars"] += 1
                    continue
                existing = surface_phrases.get(surface)
                if existing is None or cat_priority[category] > cat_priority[existing[0]]:
                    surface_phrases[surface] = (category, match_key)

        if separable and slot_count == 0 and len(elements) == 2:
            particle = elements[1]["value"]
            for fv in first_variants:
                if ALLOWED_RE.match(fv) and ALLOWED_RE.match(particle):
                    key = (fv, particle)
                    existing = separable_pairs.get(key)
                    if existing is None or cat_priority[category] > cat_priority[existing[0]]:
                        separable_pairs[key] = (category, match_key)

    SOURCE_DIR.mkdir(parents=True, exist_ok=True)

    phrases_out = SOURCE_DIR / "phrases.tsv"
    with phrases_out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# surface\tcategory\theadword\n")
        for surface in sorted(surface_phrases):
            cat, hw = surface_phrases[surface]
            fh.write(f"{surface}\t{cat}\t{hw}\n")

    sep_out = SOURCE_DIR / "separable.tsv"
    with sep_out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# verb\tparticle\tcategory\theadword\n")
        for (verb, particle) in sorted(separable_pairs):
            cat, hw = separable_pairs[(verb, particle)]
            fh.write(f"{verb}\t{particle}\t{cat}\t{hw}\n")

    surface_cats = Counter(cat for cat, _ in surface_phrases.values())
    word_len_dist = Counter(len(s.split()) for s in surface_phrases)

    meta = {
        "headwords_total": stats["headwords_included"],
        "headwords_by_category": dict(cat_headword_counts),
        "surface_phrases_total": len(surface_phrases),
        "surface_by_category": dict(surface_cats),
        "surface_word_lengths": {str(k): v for k, v in sorted(word_len_dist.items())},
        "separable_pairs_total": len(separable_pairs),
        "separable_pronouns": ALL_OBJECT_FILLERS,
        "skipped": {
            "noisy": stats["skipped_noisy"],
            "multi_slot": stats["skipped_multi_slot"],
            "chars": stats["skipped_chars"],
        },
        "sources": {
            "epd": "epd-kaikki20261003-v4 (CC BY-SA 4.0 Wiktionary via kaikki.org)",
            "ecdict": "ECDICT (MIT)",
            "epc": "LingoDew curated English video corpus phrases",
        },
    }
    (SOURCE_DIR / "lexicon-meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
