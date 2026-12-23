# Phrase Sans

**An OpenType font that automatically highlights English phrases as you type — zero JavaScript required.**

[Live Playground on lingodew.com/fonts](https://www.lingodew.com/fonts) · [Download v1.0.0 (TTF & WOFF2)](https://github.com/lingodew/phrase-sans/releases/latest) · [English Phrase Research](https://www.lingodew.com/research/english-phrasal-verbs-multi-word-expressions-youtube/)

Built by [LingoDew](https://www.lingodew.com), inspired by [Slop Sans](https://github.com/context-dot-dev/slopsans), and based on [Inter](https://rsms.me/inter/) outlines, **Phrase Sans** embeds **8,811** curated English phrases (**116,077** inflected, slot-filled, and separable surface forms) directly into OpenType `GSUB` (`calt`) rules with 3-color `COLR` v0 / `CPAL` underlines:

- **Blue (`#1B84F6`) — Phrasal Verbs & Verbal Phrases** (`4,064` headwords, e.g. *figure out*, *pick it up*, *come up with*)
- **Purple (`#9333EA`) — Idioms** (`2,790` headwords, e.g. *break the ice*, *make up your mind*, *at the end of the day*)
- **Amber (`#E58600`) — Expressions & Connectors** (`1,957` headwords, e.g. *for example*, *on my own*, *even though*)

## Key Features

- **Pure OpenType, Zero Scripts**: Works anywhere OpenType `calt` + `COLR` is supported (Chrome, Safari, Firefox, Pages, Keynote, Word, VS Code, Figma), with automatic monochrome underline fallback in non-COLR renderers.
- **Real English Grammar Matching Inside a Font**:
  - **Verb inflections**: Matches *break / breaks / broke / broken / breaking the ice*, *pick / picks / picked / picking up*, *feel / feels / felt / feeling like*.
  - **Pronoun & possessive slots**: Matches *on my / your / his / her / its / our / their own*, *make up your mind*, *by himself*.
  - **Separable phrasal verbs**: Uses a 1-to-1 length-bucketed OpenType tag pass (`@OBJ`) to match *pick me / you / him / her / it / us / them / this / that up* **without ligatures or cluster merging** — cursor movement and text selection remain 1-to-1 character accurate.
  - **Strict word boundaries & longest-match precedence**: *pick it up* highlights while *pick it upstairs* stays clean; *at the end of the day* wins over *at the end*; *going to show* avoids future-tense false alarms.
- **Zero Reflow**: All marked variants inherit Inter's exact advance widths, GPOS kerning, and mark anchors — toggling styles or categories shifts text by **0 px**.
- **Built-in OpenType Stylistic Sets**:
  - Default (`"calt" 1`): 3-color wavy underlines
  - `"ss01" 1`: Crisp solid straight underlines
  - `"ss02" 1`: Soft translucent highlighter tint (light & dark mode friendly)
  - `"ss04" 1` / `"ss05" 1` / `"ss06" 1`: Independently hide Phrasal Verbs, Idioms, or Expressions

## Quick Start

### Try the Offline Playground

Open [`dist/index.html`](dist/index.html) directly in Chrome, Safari, or Firefox.

### Install Locally

Open [`dist/PhraseSans.ttf`](dist/PhraseSans.ttf) and install it like any desktop font. Switch your editor's font to **Phrase Sans** (with Contextual Alternates enabled).

### Embed on the Web

```css
@font-face {
  font-family: "Phrase Sans";
  src: url("./PhraseSans.woff2") format("woff2");
}

.article {
  font-family: "Phrase Sans", sans-serif;
  font-feature-settings: "calt" 1;
  font-kerning: normal;
  letter-spacing: normal;
}

/* Optional: switch to solid underline ("ss01") or soft highlighter ("ss02") */
.article.solid { font-feature-settings: "calt" 1, "ss01" 1; }
.article.highlight { font-feature-settings: "calt" 1, "ss02" 1; }

/* Optional: filter to Idioms only (hide verbs via ss04 and expressions via ss06) */
.article.idioms-only { font-feature-settings: "calt" 1, "ss04" 1, "ss06" 1; }
```

## Build from Source

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.12
uv pip install -r requirements.txt

# Build dist/PhraseSans.ttf and dist/PhraseSans.woff2 from source/
.venv/bin/python build.py

# Run HarfBuzz shaping, kerning, boundary & latency verification
.venv/bin/python eval/verify.py
```

To regenerate `source/phrases.tsv` and `source/separable.tsv` from local LingoDew dictionaries:

```sh
.venv/bin/python scripts/extract_phrases.py --lingodew /path/to/lingodew
```

## Architecture

1. **`Lookup 0–2` (`PaintVerb`, `PaintIdiom`, `PaintExpr`)**: SingleSubst mapping plain letters (and temporary `.obj` glyphs) to `.verb`, `.idiom`, or `.expr`.
2. **`Lookup 4` (`MatchLong`, `calt`)**: Extension `ChainContextSubst` Format 2 matching all 3–6 word contiguous & slot-expanded phrases, longest-first.
3. **`Lookup 5–7` (`MarkObjPronouns` → `MatchSeparable` → `UntagObj`, `calt`)**: 1-to-1 tags standalone object pronouns into `@OBJ`, matches all 3-word separable phrasal verbs (`<verb> @OBJ{2..4} <particle>`), then restores every unconsumed `.obj` back to plain letters.
4. **`Lookup 8` (`MatchShort`, `calt`)**: Extension `ChainContextSubst` Format 2 matching all 2-word contiguous phrases, longest-first.
5. **`Lookup 9` (`KeepContext`, `calt`)**: Identity contextual rule across spaces preventing Chromium/Blink word-level shape caching from splitting multi-word phrases.
6. **`Lookup 10–14` (`ss04`–`ss06`, `ss01`, `ss02`)**: Composable category hide toggles followed by Solid Underline (`ss01`) and Translucent Highlight (`ss02`) style switches.

## Credits & Licenses

- **Base Font**: [Inter Regular 4.1](https://github.com/rsms/inter) under the [SIL Open Font License 1.1](dist/OFL.txt).
- **Phrase Lexicon**: Curated English multi-word expressions from Wiktionary via kaikki.org (CC BY-SA 4.0) with verb inflections from ECDICT (MIT). See [`dist/ThirdPartyNotices.txt`](dist/ThirdPartyNotices.txt).
- **Inspiration**: [Slop Sans](https://github.com/context-dot-dev/slopsans) by Context.dev.
