#!/usr/bin/env python3
"""Build Phrase Sans — an OpenType font that automatically highlights English phrases.

Architecture:
  - Base outlines: Inter Regular (SIL OFL 1.1, upm = 2048)
  - 3-color semantic annotations via COLR v0 + CPAL (with monochrome glyf fallback):
      * verb  (Blue   #1B84F6): Phrasal verbs & verbal phrases
      * idiom (Purple #9333EA): Figurative idioms
      * expr  (Amber  #E58600): Expressions, prepositional phrases & connectors
  - OpenType GSUB features:
      * calt (on by default): 5-pass 1-to-1 contextual phrase matcher
          1. MatchLong      : 3–6 word contiguous & slot-expanded phrases (longest first)
          2. MarkObjPronouns: 1-to-1 temporary tag on standalone object pronouns
          3. MatchSeparable : 3-word separable phrasal verbs (`pick <pronoun> up`)
          4. UntagObj       : restore any unconsumed object-pronoun tags to plain glyphs
          5. MatchShort     : 2-word contiguous phrases (longest first)
          6. KeepContext    : prevents Blink/HarfBuzz per-word shaping cache splits
      * ss01: Solid straight underline style (instead of default wavy)
      * ss02: Soft translucent highlighter tint (light & dark background friendly)
      * ss04: Hide phrasal verbs / verbal phrases
      * ss05: Hide idioms
      * ss06: Hide expressions / connectors
  - Preserves Inter's original GPOS kerning & mark anchors across every variant so
    toggling any feature causes zero text reflow.
"""

from __future__ import annotations

import json
import shutil
import time
from collections import defaultdict
from pathlib import Path
from string import ascii_lowercase

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.otlLib.builder import buildCoverage, buildLookup
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

from typography import restore_layout

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
DIST = ROOT / "dist"

CATEGORIES = ("verb", "idiom", "expr")
CAT_LOOKUP_INDEX = {"verb": 0, "idiom": 1, "expr": 2}

# CPAL RGBA palette (sRGB 0..1)
# 0..2: underline colors (verb blue, idiom purple, expr amber)
# 3..5: soft translucent highlighter tints (works on both light & dark surfaces)
PALETTE = [
    (0.106, 0.518, 0.965, 1.00),  # 0: #1B84F6 (verb)
    (0.576, 0.200, 0.918, 1.00),  # 1: #9333EA (idiom)
    (0.898, 0.525, 0.000, 1.00),  # 2: #E58600 (expr)
    (0.106, 0.518, 0.965, 0.17),  # 3: #1B84F6 @ 17% (verb highlight)
    (0.576, 0.200, 0.918, 0.16),  # 4: #9333EA @ 16% (idiom highlight)
    (0.961, 0.620, 0.043, 0.20),  # 5: #F59E0B @ 20% (expr highlight)
]

OBJECT_PRONOUNS = ("me", "it", "us", "you", "him", "her", "them", "this", "that")
OBJECT_PRONOUN_LETTERS = sorted(set("".join(OBJECT_PRONOUNS)))
OBJECT_PRONOUN_LENGTHS = (2, 3, 4)

# Safe byte budget per ChainContextSubst Format 2 subtable (< 65,535 byte 16-bit offset limit)
SUBTABLE_BYTE_BUDGET = 42_000


def set_names(font: TTFont) -> None:
    names = font["name"]
    # Keep copyright (0), license description (13), license URL (14) from Inter OFL
    names.names = [n for n in names.names if n.nameID in (0, 13, 14)]
    for name_id, value in {
        1: "Phrase Sans",
        2: "Regular",
        3: "Phrase Sans Regular 1.000",
        4: "Phrase Sans Regular",
        5: "Version 1.000",
        6: "PhraseSans-Regular",
        10: (
            "An OpenType font that automatically highlights English phrasal verbs, "
            "idioms, and everyday expressions as you type. Outlines from Inter (SIL OFL 1.1); "
            "phrase lexicon derived from Wiktionary/kaikki (CC BY-SA 4.0) and ECDICT (MIT)."
        ),
    }.items():
        names.setName(value, name_id, 3, 1, 0x409)
    font["head"].fontRevision = 1.0


def _draw_wave(width: int) -> object:
    """Draw a seamless wavy underline contour that joins cleanly across glyph edges."""
    pen = TTGlyphPen(None)
    # Complete cycles meet at the exact same height and slope at x=0 and x=width.
    cycles = max(1, round(width / 560))
    quarter = width / (cycles * 4)
    amplitude = round(quarter * 0.42)
    bottom_center = -516
    top_center = -426
    pen.moveTo((0, bottom_center))
    for start, direction, center in [(0, 1, bottom_center), (width, -1, top_center)]:
        if direction < 0:
            pen.lineTo((width, center))
        for i in range(2 * cycles):
            x = start + direction * 2 * i * quarter
            y = center + direction * (-1) ** i * amplitude
            pen.qCurveTo(
                (round(x + direction * quarter), center + 2 * (y - center)),
                (round(x + direction * 2 * quarter), center),
            )
    pen.closePath()
    return pen.glyph()


def _draw_rect(width: int, y_bottom: int, y_top: int) -> object:
    """Draw a seamless full-advance rectangle contour (solid underline or highlighter)."""
    pen = TTGlyphPen(None)
    pen.moveTo((0, y_bottom))
    pen.lineTo((width, y_bottom))
    pen.lineTo((width, y_top))
    pen.lineTo((0, y_top))
    pen.closePath()
    return pen.glyph()


def _make_composite(glyf, components: list[str]):
    pen = TTGlyphPen(glyf)
    for comp in components:
        pen.addComponent(comp, (1, 0, 0, 1, 0, 0))
    return pen.glyph()


def build_annotation_glyphs(
    font: TTFont,
    phrase_glyphs: set[str],
    obj_glyphs: set[str],
) -> dict[str, list[str]]:
    """Create outline helpers, 3-category x 3-style composites, temporary .obj glyphs,
    and COLR v0 + CPAL tables.

    Returns aliases_by_base mapping each plain glyph name to all its marked variants
    for GPOS kerning & mark-anchor restoration.
    """
    glyf = font["glyf"]
    hmtx = font["hmtx"]

    # Put ALL visible Unicode glyphs in COLR as foreground layers so Chrome rasterizes
    # plain and highlighted glyphs through the exact same color-glyph path (identical weight!).
    layers: dict[str, list[tuple[str, int]]] = {
        g: [(g, 0xFFFF)]
        for g in set(font.getBestCmap().values())
        if glyf[g].numberOfContours != 0
    }

    aliases_by_base: dict[str, list[str]] = defaultdict(list)

    for name in sorted(phrase_glyphs):
        width, bearing = hmtx[name]
        is_space = name == "space"

        # 1. Shared geometry contours for this glyph width
        wave_name = f"{name}.wave"
        bar_name = f"{name}.bar"
        hl_name = f"{name}.hl"

        glyf[wave_name] = _draw_wave(width)
        hmtx[wave_name] = (width, 0)

        glyf[bar_name] = _draw_rect(width, -420, -320)
        hmtx[bar_name] = (width, 0)

        glyf[hl_name] = _draw_rect(width, -280, 1560)
        hmtx[hl_name] = (width, 0)

        # 2. Category x style marked composite glyphs
        for cat_idx, cat in enumerate(CATEGORIES):
            # (a) Default: wavy underline
            g_wave = f"{name}.{cat}"
            comps = [wave_name] if is_space else [name, wave_name]
            glyf[g_wave] = _make_composite(glyf, comps)
            hmtx[g_wave] = (width, min(0, bearing))
            # Paint underline behind foreground glyph so descenders (g, y, p, q) stay crisp on top
            layers[g_wave] = (
                [(wave_name, cat_idx)]
                if is_space
                else [(wave_name, cat_idx), (name, 0xFFFF)]
            )
            aliases_by_base[name].append(g_wave)

            # (b) ss01: crisp solid underline
            g_bar = f"{name}.{cat}.bar"
            comps_bar = [bar_name] if is_space else [name, bar_name]
            glyf[g_bar] = _make_composite(glyf, comps_bar)
            hmtx[g_bar] = (width, min(0, bearing))
            layers[g_bar] = (
                [(bar_name, cat_idx)]
                if is_space
                else [(bar_name, cat_idx), (name, 0xFFFF)]
            )
            aliases_by_base[name].append(g_bar)

            # (c) ss02: soft translucent highlighter band (monochrome fallback uses thin bar!)
            g_hl = f"{name}.{cat}.hl"
            glyf[g_hl] = _make_composite(glyf, comps_bar)
            hmtx[g_hl] = (width, min(0, bearing))
            layers[g_hl] = (
                [(hl_name, cat_idx + 3)]
                if is_space
                else [(hl_name, cat_idx + 3), (name, 0xFFFF)]
            )
            aliases_by_base[name].append(g_hl)

        # 3. Temporary 1-to-1 object-pronoun tag glyphs (always untagged or painted before render)
        if name in obj_glyphs:
            g_obj = f"{name}.obj"
            glyf[g_obj] = _make_composite(glyf, [name])
            hmtx[g_obj] = (width, bearing)
            layers[g_obj] = [(name, 0xFFFF)]

    # Prevent Windows GDI/DirectWrite from clipping the bottom troughs of wavy underlines.
    # Inter 4.1 already sets USE_TYPO_METRICS (fsSelection bit 7), so line height stays unchanged.
    if font["OS/2"].usWinDescent < 610:
        font["OS/2"].usWinDescent = 610

    font["COLR"] = buildCOLR(layers, version=0)
    font["CPAL"] = buildCPAL([PALETTE])
    return dict(aliases_by_base)


def _subst_record(seq_index: int, lookup_index: int) -> ot.SubstLookupRecord:
    action = ot.SubstLookupRecord()
    action.SequenceIndex = seq_index
    action.LookupListIndex = lookup_index
    return action


def _make_chain_rule(
    seq: list[int],
    *,
    before: bool = False,
    after: bool = False,
    paint_lookup: int = 0,
) -> ot.ChainSubClassRule:
    r = ot.ChainSubClassRule()
    r.Backtrack = [1] if before else []
    r.Input = seq[1:]
    r.LookAhead = [1] if after else []
    r.SubstLookupRecord = (
        [] if (before or after) else [_subst_record(i, paint_lookup) for i in range(len(seq))]
    )
    return r


def _estimate_rule_pair_bytes(seq_len: int) -> int:
    """Conservative upper bound on bytes for [after-guard rule, match rule] in Format 2."""
    # Guard rule: ~10 + 2*(seq_len-1) + 2 (lookahead) + 2 (offset entry)
    # Match rule: ~10 + 2*(seq_len-1) + 4*seq_len + 2 (offset entry)
    return 32 + 8 * seq_len


def build_chain_dict_lookup(
    font: TTFont,
    input_classdefs: dict[str, int],
    first_glyphs_by_code: dict[int, list[str]],
    boundary_glyphs: set[str],
    entries: list[tuple[list[int], int]],
) -> ot.Lookup:
    """Compile a list of (class_seq, paint_lookup_idx) rules into an Extension
    ChainContextSubst Format 2 lookup.

    Entries are grouped by first class and sorted longest-first within each group so
    longer phrases always win over prefixes, and each subtable stays strictly within
    the 64 KiB 16-bit offset limit with single-letter Coverage for fast HarfBuzz shaping.
    """
    glyph_order = font.getReverseGlyphMap()
    inputs = ot.ClassDef()
    inputs.classDefs = dict(input_classdefs)
    boundary = ot.ClassDef()
    boundary.classDefs = {g: 1 for g in boundary_glyphs}
    max_class = max(input_classdefs.values())

    by_first: dict[int, list[tuple[list[int], int]]] = defaultdict(list)
    for seq, paint_idx in entries:
        by_first[seq[0]].append((seq, paint_idx))

    subtables: list[ot.ChainContextSubst] = []
    for first_code in sorted(by_first):
        # Longest-first ensures e.g. "at the end of the day" beats "at the end"
        group_entries = sorted(by_first[first_code], key=lambda item: (-len(item[0]), item[0]))
        batches: list[list[tuple[list[int], int]]] = []
        current: list[tuple[list[int], int]] = []
        byte_budget = 0
        for item in group_entries:
            cost = _estimate_rule_pair_bytes(len(item[0]))
            if current and byte_budget + cost > SUBTABLE_BYTE_BUDGET:
                batches.append(current)
                current = []
                byte_budget = 0
            current.append(item)
            byte_budget += cost
        if current:
            batches.append(current)

        cov = buildCoverage(first_glyphs_by_code[first_code], glyph_order)
        for batch in batches:
            t = ot.ChainContextSubst()
            t.Format = 2
            t.InputClassDef = inputs
            t.BacktrackClassDef = t.LookAheadClassDef = boundary
            t.Coverage = cov
            t.ChainSubClassSet = [None] * (max_class + 1)

            cset = ot.ChainSubClassSet()
            # Rule 0: reject if preceded by any word letter (plain OR already highlighted)
            rules = [_make_chain_rule([first_code], before=True)]
            for seq, paint_idx in batch:
                # Reject if followed by any word letter; otherwise paint every glyph in seq
                rules.append(_make_chain_rule(seq, after=True))
                rules.append(_make_chain_rule(seq, paint_lookup=paint_idx))
            cset.ChainSubClassRule = rules
            t.ChainSubClassSet[first_code] = cset
            subtables.append(t)

    return buildLookup(subtables, table="GSUB", extension=True)


def build_single_subst_lookup(mapping: dict[str, str], glyph_order: dict[str, int]) -> ot.Lookup:
    sub = ot.SingleSubst()
    sub.mapping = mapping
    return buildLookup([sub], table="GSUB")


def build_keep_context_lookup(run_glyphs: set[str], glyph_order: dict[str, int]) -> ot.Lookup:
    """Identity contextual substitution across letters + space.

    Forces Chromium/Blink HarfBuzzShaper to shape entire lines as continuous runs
    instead of caching isolated words across spaces.
    """
    cdef = ot.ClassDef()
    cdef.classDefs = {g: 1 for g in run_glyphs}
    t = ot.ChainContextSubst()
    t.Format = 2
    t.InputClassDef = t.BacktrackClassDef = t.LookAheadClassDef = cdef
    t.Coverage = buildCoverage(run_glyphs, glyph_order)
    t.ChainSubClassSet = [None, ot.ChainSubClassSet()]
    r = ot.ChainSubClassRule()
    r.Backtrack = [1]
    r.Input = []
    r.LookAhead = []
    r.SubstLookupRecord = []
    t.ChainSubClassSet[1].ChainSubClassRule = [r]
    return buildLookup([t], table="GSUB")


def load_lexicon():
    long_phrases: list[tuple[str, str]] = []
    short_phrases: list[tuple[str, str]] = []
    for line in (SOURCE / "phrases.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        surface, cat, _headword = line.split("\t")
        if len(surface.split()) >= 3:
            long_phrases.append((surface, cat))
        else:
            short_phrases.append((surface, cat))

    separable_pairs: list[tuple[str, str, str]] = []
    for line in (SOURCE / "separable.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        verb, particle, cat, _headword = line.split("\t")
        separable_pairs.append((verb, particle, cat))

    return long_phrases, short_phrases, separable_pairs


def build_gsub(
    font: TTFont,
    groups: dict[str, list[str]],
    letters: set[str],
    obj_glyphs: set[str],
    long_phrases: list[tuple[str, str]],
    short_phrases: list[tuple[str, str]],
    separable_pairs: list[tuple[str, str, str]],
) -> None:
    """Construct the complete GSUB table programmatically for maximum speed & precision."""
    glyph_order = font.getReverseGlyphMap()
    all_phrase_glyphs = sorted(set().union(*groups.values()))

    # Character class codes: 1..len(groups) for plain characters; OBJ_CLASS for all .obj glyphs
    char_codes = {c: idx + 1 for idx, c in enumerate(groups)}
    obj_class = len(groups) + 1

    plain_input_classdefs = {g: char_codes[c] for c, names in groups.items() for g in names}
    sep_input_classdefs = dict(plain_input_classdefs)
    for g in obj_glyphs:
        sep_input_classdefs[f"{g}.obj"] = obj_class

    first_glyphs_by_code = {char_codes[c]: list(names) for c, names in groups.items()}

    # Word-boundary class includes plain letters AND all already-highlighted letters
    boundary_letters = set(letters)
    for g in letters:
        for cat in CATEGORIES:
            boundary_letters.add(f"{g}.{cat}")
    boundary_with_obj = set(boundary_letters) | {f"{g}.obj" for g in obj_glyphs}

    # --- Lookup 0..2: PaintVerb, PaintIdiom, PaintExpr (include .obj -> .cat!) ---
    lookups: list[ot.Lookup] = []
    for cat in CATEGORIES:
        mapping = {g: f"{g}.{cat}" for g in all_phrase_glyphs}
        for g in obj_glyphs:
            mapping[f"{g}.obj"] = f"{g}.{cat}"
        lookups.append(build_single_subst_lookup(mapping, glyph_order))

    # --- Lookup 3: TagObj (plain pronoun letter -> .obj) ---
    tag_obj_idx = len(lookups)
    lookups.append(
        build_single_subst_lookup({g: f"{g}.obj" for g in obj_glyphs}, glyph_order)
    )

    # --- Lookup 4: MatchLong (3–6 word contiguous & slot phrases) ---
    match_long_idx = len(lookups)
    long_entries = [
        ([char_codes[ch] for ch in surface], CAT_LOOKUP_INDEX[cat])
        for surface, cat in long_phrases
    ]
    lookups.append(
        build_chain_dict_lookup(
            font, plain_input_classdefs, first_glyphs_by_code, boundary_letters, long_entries
        )
    )

    # --- Lookup 5: MarkObjPronouns (1-to-1 tag standalone object pronouns) ---
    mark_obj_idx = len(lookups)
    pron_entries = [
        ([char_codes[ch] for ch in pron], tag_obj_idx) for pron in OBJECT_PRONOUNS
    ]
    lookups.append(
        build_chain_dict_lookup(
            font, plain_input_classdefs, first_glyphs_by_code, boundary_with_obj, pron_entries
        )
    )

    # --- Lookup 6: MatchSeparable (3-word separable phrasal verbs: <verb> @OBJ{2..4} <particle>) ---
    match_sep_idx = len(lookups)
    space_code = char_codes[" "]
    sep_entries: list[tuple[list[int], int]] = []
    for verb, particle, cat in separable_pairs:
        v_codes = [char_codes[ch] for ch in verb]
        p_codes = [char_codes[ch] for ch in particle]
        paint_idx = CAT_LOOKUP_INDEX[cat]
        for obj_len in OBJECT_PRONOUN_LENGTHS:
            seq = v_codes + [space_code] + [obj_class] * obj_len + [space_code] + p_codes
            sep_entries.append((seq, paint_idx))
    lookups.append(
        build_chain_dict_lookup(
            font, sep_input_classdefs, first_glyphs_by_code, boundary_with_obj, sep_entries
        )
    )

    # --- Lookup 7: UntagObj (restore all unconsumed .obj back to plain glyphs) ---
    untag_obj_idx = len(lookups)
    lookups.append(
        build_single_subst_lookup({f"{g}.obj": g for g in obj_glyphs}, glyph_order)
    )

    # --- Lookup 8: MatchShort (2-word contiguous phrases) ---
    match_short_idx = len(lookups)
    short_entries = [
        ([char_codes[ch] for ch in surface], CAT_LOOKUP_INDEX[cat])
        for surface, cat in short_phrases
    ]
    lookups.append(
        build_chain_dict_lookup(
            font, plain_input_classdefs, first_glyphs_by_code, boundary_letters, short_entries
        )
    )

    # --- Lookup 9: KeepContext (prevent browser word-cache splitting across spaces) ---
    keep_ctx_idx = len(lookups)
    keep_glyphs = set(all_phrase_glyphs) | {
        f"{g}.{cat}" for g in all_phrase_glyphs for cat in CATEGORIES
    }
    lookups.append(build_keep_context_lookup(keep_glyphs, glyph_order))

    # --- Lookups 10..12: HideVerb (ss04), HideIdiom (ss05), HideExpr (ss06) ---
    hide_indices: dict[str, int] = {}
    for cat in CATEGORIES:
        hide_indices[cat] = len(lookups)
        lookups.append(
            build_single_subst_lookup(
                {f"{g}.{cat}": g for g in all_phrase_glyphs}, glyph_order
            )
        )

    # --- Lookup 13: StyleSolid (ss01) ---
    style_solid_idx = len(lookups)
    lookups.append(
        build_single_subst_lookup(
            {f"{g}.{cat}": f"{g}.{cat}.bar" for g in all_phrase_glyphs for cat in CATEGORIES},
            glyph_order,
        )
    )

    # --- Lookup 14: StyleHighlight (ss02) ---
    style_hl_idx = len(lookups)
    hl_map = {}
    for g in all_phrase_glyphs:
        for cat in CATEGORIES:
            hl_map[f"{g}.{cat}"] = f"{g}.{cat}.hl"
            hl_map[f"{g}.{cat}.bar"] = f"{g}.{cat}.hl"
    lookups.append(build_single_subst_lookup(hl_map, glyph_order))

    # --- Assemble GSUB FeatureList & ScriptList ---
    # Seed a minimal GSUB skeleton via feaLib so ScriptList/LangSys structures are 100% valid
    addOpenTypeFeaturesFromString(
        font,
        """
        languagesystem DFLT dflt;
        languagesystem latn dflt;
        feature calt { sub space by space; } calt;
        feature ss01 { sub space by space; } ss01;
        feature ss02 { sub space by space; } ss02;
        feature ss04 { sub space by space; } ss04;
        feature ss05 { sub space by space; } ss05;
        feature ss06 { sub space by space; } ss06;
        """,
    )

    gsub = font["GSUB"].table
    gsub.LookupList.Lookup = lookups
    gsub.LookupList.LookupCount = len(lookups)

    feature_map = {
        "calt": [
            match_long_idx,
            mark_obj_idx,
            match_sep_idx,
            untag_obj_idx,
            match_short_idx,
            keep_ctx_idx,
        ],
        "ss01": [style_solid_idx],
        "ss02": [style_hl_idx],
        "ss04": [hide_indices["verb"]],
        "ss05": [hide_indices["idiom"]],
        "ss06": [hide_indices["expr"]],
    }
    for rec in gsub.FeatureList.FeatureRecord:
        idxs = feature_map[rec.FeatureTag]
        rec.Feature.LookupListIndex = idxs
        rec.Feature.LookupCount = len(idxs)

    total_subtables = sum(len(lk.SubTable) for lk in lookups)
    print(
        f"GSUB compiled: {len(lookups)} lookups, {total_subtables} subtables "
        f"(long={len(long_entries)}, sep={len(sep_entries)}, short={len(short_entries)})"
    )


def main() -> None:
    t0 = time.perf_counter()
    DIST.mkdir(exist_ok=True)

    font = TTFont(SOURCE / "Inter-Regular.ttf", recalcTimestamp=False)
    original_gpos = font["GPOS"]
    original_gdef = font["GDEF"]
    for tag in ("GSUB", "GPOS", "STAT"):
        if tag in font:
            del font[tag]

    set_names(font)

    cmap = font.getBestCmap()
    groups: dict[str, list[str]] = {
        c: sorted({cmap[ord(v)] for v in variants})
        for c, variants in (
            [(c, c + c.upper()) for c in ascii_lowercase]
            + [(c, c) for c in " 0123456789"]
            + [("'", "'’")]
        )
    }
    letters = {g for c in ascii_lowercase for g in groups[c]}
    obj_glyphs = {g for c in OBJECT_PRONOUN_LETTERS for g in groups[c]}
    phrase_glyphs = set().union(*groups.values())

    aliases_by_base = build_annotation_glyphs(font, phrase_glyphs, obj_glyphs)
    font.getReverseGlyphMap(rebuild=True)

    long_phrases, short_phrases, separable_pairs = load_lexicon()
    build_gsub(
        font,
        groups,
        letters,
        obj_glyphs,
        long_phrases,
        short_phrases,
        separable_pairs,
    )

    font["GDEF"] = original_gdef
    restore_layout(font, original_gpos, aliases_by_base)

    ttf_path = DIST / "PhraseSans.ttf"
    woff2_path = DIST / "PhraseSans.woff2"
    font.save(ttf_path)

    font.flavor = "woff2"
    font.save(woff2_path)

    shutil.copy(SOURCE / "Inter-OFL.txt", DIST / "OFL.txt")

    dt = time.perf_counter() - t0
    print(
        f"Built {ttf_path.name} ({ttf_path.stat().st_size / 1024 / 1024:.2f} MiB) and "
        f"{woff2_path.name} ({woff2_path.stat().st_size / 1024:.1f} KiB) in {dt:.1f}s"
    )


if __name__ == "__main__":
    main()
