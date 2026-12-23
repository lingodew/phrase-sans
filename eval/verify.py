#!/usr/bin/env python3
"""Comprehensive HarfBuzz verification for PhraseSans.ttf and PhraseSans.woff2.

Tests:
  1. Exact phrase span & category matching (verb, idiom, expr)
  2. Verb inflections, slot fillers, and 3-word separable phrasal verbs
  3. Strict word-boundary guards & false-positive resistance (e.g. `going to`)
  4. Longest-match precedence across categories & passes
  5. Case-insensitivity & curly/straight apostrophe equivalence
  6. Zero leaked `.obj` temporary glyphs
  7. Orthogonal Stylistic Set toggles: ss01 (solid), ss02 (highlight), ss04/05/06 (category filters)
  8. Bit-for-bit identical glyph advances & GPOS kerning between plain and marked states
  9. HarfBuzz shaping latency on a realistic multi-paragraph English passage
"""

from __future__ import annotations

import sys
import time
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]

SUFFIX_TO_CAT = {
    ".verb": ("verb", "wave"),
    ".idiom": ("idiom", "wave"),
    ".expr": ("expr", "wave"),
    ".verb.bar": ("verb", "bar"),
    ".idiom.bar": ("idiom", "bar"),
    ".expr.bar": ("expr", "bar"),
    ".verb.hl": ("verb", "hl"),
    ".idiom.hl": ("idiom", "hl"),
    ".expr.hl": ("expr", "hl"),
}


def load_font(path: Path) -> tuple[TTFont, hb.Font]:
    tt = TTFont(path)
    if tt.flavor:
        tt.flavor = None
        buf = BytesIO()
        tt.save(buf)
        raw = buf.getvalue()
    else:
        raw = path.read_bytes()
    hb_font = hb.Font(hb.Face(raw))
    assert hb_font.face.glyph_count == len(tt.getGlyphOrder())
    return tt, hb_font


def strip_variant(name: str) -> tuple[str, str | None, str | None]:
    for suffix, (cat, style) in sorted(SUFFIX_TO_CAT.items(), key=lambda kv: -len(kv[0])):
        if name.endswith(suffix):
            return name[: -len(suffix)], cat, style
    return name, None, None


def shape(tt: TTFont, hb_font: hb.Font, text: str, **features):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf, features)
    return [
        (i.cluster, tt.getGlyphName(i.codepoint), p.x_advance, p.x_offset, p.y_offset)
        for i, p in zip(buf.glyph_infos, buf.glyph_positions)
    ]


def spans(tt: TTFont, hb_font: hb.Font, text: str, **features) -> list[tuple[str, str, str]]:
    """Return list of (substring, category, style) spans highlighted in `text`."""
    shaped = shape(tt, hb_font, text, **features)
    assert len(shaped) == len(text), f"1-to-1 glyph count broken on {text!r}: {len(shaped)} != {len(text)}"
    for _, gname, *_ in shaped:
        assert not gname.endswith(".obj"), f"Leaked .obj glyph {gname!r} in {text!r}"

    out: list[tuple[str, str, str]] = []
    cur_start = None
    cur_key = None
    for idx, (_, gname, *_) in enumerate(shaped):
        _, cat, style = strip_variant(gname)
        key = (cat, style) if cat else None
        if key != cur_key:
            if cur_key is not None and cur_start is not None:
                out.append((text[cur_start:idx], cur_key[0], cur_key[1]))
            cur_start = idx if key is not None else None
            cur_key = key
    if cur_key is not None and cur_start is not None:
        out.append((text[cur_start:], cur_key[0], cur_key[1]))
    return out


def verify_font(path: Path) -> None:
    print(f"\n=== Verifying {path.name} ===")
    tt, hb_font = load_font(path)

    # 1. Exact span, category, inflection, slot, separable, and boundary contract
    cases: list[tuple[str, list[tuple[str, str]]]] = [
        # Core 3 categories
        (
            "For example, we need to figure out how to break the ice.",
            [("For example", "expr"), ("figure out", "verb"), ("break the ice", "idiom")],
        ),
        # Verb inflections on phrasal verbs & verbal idioms
        (
            "She broke the ice, spilled the beans, and felt like walking away.",
            [
                ("broke the ice", "idiom"),
                ("spilled the beans", "idiom"),
                ("felt like", "idiom"),
                ("walking away", "verb"),
            ],
        ),
        # Slot expansions (possessive, reflexive, person/thing)
        (
            "He made up his mind to live on his own and look after himself.",
            [
                ("made up his mind", "idiom"),
                ("on his own", "expr"),
                ("look after", "verb"),
            ],
        ),
        # Separable phrasal verbs (2, 3, and 4 letter pronouns) + case insensitivity
        (
            "Pick it up, figure them out, and don't turn her down.",
            [
                ("Pick it up", "verb"),
                ("figure them out", "verb"),
                ("turn her down", "verb"),
            ],
        ),
        # Separable beats shorter 2-word verb+pronoun (`nail it down` > `nail it`)
        (
            "Let's nail it down before we nail it.",
            [("nail it down", "verb"), ("nail it", "verb")],
        ),
        # Longest-match precedence across categories
        (
            "At the end of the day, it comes down to whether you make up your mind.",
            [
                ("At the end of the day", "idiom"),
                ("comes down to", "verb"),
                ("make up your mind", "idiom"),
            ],
        ),
        # Curly vs straight apostrophe
        (
            "By the way, that’s it — that's it for now.",
            [("By the way", "idiom"), ("that’s it", "expr"), ("that's it", "expr"), ("for now", "expr")],
        ),
        # Strict word-boundary guards (ZERO false alarms!)
        ("Let us pick upstairs and figure outer limits.", []),
        ("We are going to show you the blueprint tomorrow.", []),
        ("She picked it upstairs quickly.", []),
        ("A pickup truck drove past the breakdown lane.", []),
        ("No match when words stay ordinary and plain.", []),
        # Object pronouns outside separable verbs must NOT leak .obj or highlight!
        ("Tell me you saw him and her with it, us, them, this, and that.", []),
    ]

    for text, expected in cases:
        actual = [(s, c) for s, c, _ in spans(tt, hb_font, text, calt=True)]
        assert actual == expected, f"\nText:     {text!r}\nExpected: {expected}\nActual:   {actual}"
    print(f"  [PASS] {len(cases)} exact contract & boundary test cases")

    # 2. Stylistic Set style & filter toggles
    sample = "For example, she picked them up and broke the ice."
    assert spans(tt, hb_font, sample, calt=False) == []
    assert spans(tt, hb_font, sample, calt=True) == [
        ("For example", "expr", "wave"),
        ("picked them up", "verb", "wave"),
        ("broke the ice", "idiom", "wave"),
    ]
    assert spans(tt, hb_font, sample, calt=True, ss01=True) == [
        ("For example", "expr", "bar"),
        ("picked them up", "verb", "bar"),
        ("broke the ice", "idiom", "bar"),
    ]
    assert spans(tt, hb_font, sample, calt=True, ss02=True) == [
        ("For example", "expr", "hl"),
        ("picked them up", "verb", "hl"),
        ("broke the ice", "idiom", "hl"),
    ]
    # Hide Verbs (ss04) + Solid style (ss01) compose cleanly
    assert spans(tt, hb_font, sample, calt=True, ss04=True, ss01=True) == [
        ("For example", "expr", "bar"),
        ("broke the ice", "idiom", "bar"),
    ]
    # Hide Idioms (ss05) + Hide Expressions (ss06) leaves only Verbs in Highlight (ss02)
    assert spans(tt, hb_font, sample, calt=True, ss05=True, ss06=True, ss02=True) == [
        ("picked them up", "verb", "hl"),
    ]
    print("  [PASS] calt / ss01 (solid) / ss02 (highlight) / ss04-06 (category filters)")

    # 3. Bit-for-bit identical kerning & advance widths across all visual modes
    kern_sentences = [
        "At the end of the day, We’re trying to figure it out, AVATAR & WAVE.",
        "“Pick it up,” Tom told Vera, “for example, to break the ice!”",
        "Of course, she made up her mind right away — by the way, look out!",
        "Year 2026: 100 percent of us came up with a way to move on.",
    ]
    for sent in kern_sentences:
        baseline = shape(tt, hb_font, sent, calt=False, kern=True)
        for mode_name, feats in [
            ("wavy", {"calt": True, "kern": True}),
            ("solid", {"calt": True, "ss01": True, "kern": True}),
            ("highlight", {"calt": True, "ss02": True, "kern": True}),
            ("verbs-only", {"calt": True, "ss05": True, "ss06": True, "kern": True}),
        ]:
            shaped = shape(tt, hb_font, sent, **feats)
            normalized = [(cl, strip_variant(gn)[0], xa, xo, yo) for cl, gn, xa, xo, yo in shaped]
            assert normalized == baseline, (
                f"Metric/kerning mismatch in mode={mode_name} on {sent!r}:\n"
                f"  diff: {[ (a, b) for a, b in zip(baseline, normalized) if a != b ][:5]}"
            )
    # Also verify kerning is actually active (negative deltas on classic pairs)
    for pair in ("AV", "VA", "To", "Wa", "Yo", "Te"):
        with_k = sum(r[2] for r in shape(tt, hb_font, pair, calt=False, kern=True))
        no_k = sum(r[2] for r in shape(tt, hb_font, pair, calt=False, kern=False))
        assert with_k < no_k, f"Kerning missing for {pair}: with={with_k}, without={no_k}"
    print("  [PASS] Zero metric/kerning reflow across all modes + active Inter kerning")

    # 4. HarfBuzz shaping speed benchmark (~250 words)
    passage = (
        "When I first moved to a new city on my own, I felt like I had bitten off more than "
        "I could chew. At first, even simple errands turned out to be harder than expected, "
        "and I had to figure them out step by step. For example, I couldn't make up my mind "
        "about which neighborhood to settle down in, so I spent weeks looking around and "
        "checking out tiny apartments. By the way, my neighbors really broke the ice when "
        "they invited me over for dinner and helped me pick up a few local habits. Over time, "
        "things started to fall into place. Of course, there were still days when I wanted "
        "to give up, especially when work piled up at the same time. Even though it took "
        "a while to get used to the pace, at the end of the day I'm glad I stuck with it "
        "and didn't back down. Now that everything has settled down, I look forward to "
        "catching up with friends every weekend and hanging out at our favorite café."
    ) * 2
    t0 = time.perf_counter()
    iters = 20
    for _ in range(iters):
        found = spans(tt, hb_font, passage, calt=True, kern=True)
    ms_per_run = (time.perf_counter() - t0) * 1000 / iters
    print(
        f"  [PASS] Shaping speed: {ms_per_run:.2f} ms / {len(passage)} chars "
        f"({len(found)} phrase hits)"
    )


def main() -> None:
    targets = [Path(p) for p in sys.argv[1:]] or [
        ROOT / "dist/PhraseSans.ttf",
        ROOT / "dist/PhraseSans.woff2",
    ]
    for path in targets:
        verify_font(path)
    print("\nALL CHECKS PASSED!")


if __name__ == "__main__":
    main()
