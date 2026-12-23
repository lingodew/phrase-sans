# [![Phrase Sans by LingoDew — a pen draws colorful wavy ribbons across an open English book](docs/assets/phrase-sans.png)](https://www.lingodew.com/phrase-sans)

<p align="center">
  <strong>A font that highlights English phrases as you type.</strong><br>
  Paste a transcript, article, or draft — spot phrasal verbs, idioms, and everyday expressions with zero JavaScript.
</p>

<p align="center">
  <a href="https://www.lingodew.com/phrase-sans"><strong>Open playground</strong></a> ·
  <a href="https://github.com/lingodew/phrase-sans/releases/latest">Download v1.0.0</a> ·
  <a href="docs/assets/phrase-sans-promo.mp4">Watch teaser (0:24)</a> ·
  <a href="#install">Install</a> ·
  <a href="#how-it-works">How it works</a>
</p>

[![Typing “She picked it up” triggers a blue squiggle. Extending it to “She picked it upstairs.” clears the underline immediately. Then typing “On my own, I broke the ice and figured it out.” lights up all three semantic colors and flips from Wavy to Highlight.](docs/assets/demo.gif)](https://www.lingodew.com/phrase-sans)

Type **She picked it up**. Now add **stairs.** directly after the last letter. The blue underline disappears as soon as “up” becomes “upstairs.”

The font does all of this purely with OpenType contextual alternates (`GSUB calt`) and color layers (`COLR` v0 / `CPAL`). It packs **8,811** curated English phrases — expanded into **116,077** inflected, slot-filled, and separable forms — into a single **726 KB** WOFF2 font with **0 px** layout shift.

- **Blue (`#1B84F6`) — Phrasal Verbs & Verbal Phrases** (`4,064` headwords, e.g. *figure out*, *pick it up*, *come up with*)
- **Purple (`#9333EA`) — Idioms** (`2,790` headwords, e.g. *break the ice*, *make up your mind*, *at the end of the day*)
- **Amber (`#E58600`) — Expressions & Connectors** (`1,957` headwords, e.g. *for example*, *on my own*, *even though*)

## Install

**On your computer**, download [PhraseSans.ttf](https://github.com/lingodew/phrase-sans/releases/download/v1.0.0/PhraseSans.ttf), open it, and choose **Install**. Switch any editor that supports OpenType contextual alternates to **Phrase Sans**.

**On the web**, put [PhraseSans.woff2](dist/PhraseSans.woff2) beside your stylesheet.

```css
@font-face {
  font-family: "Phrase Sans";
  src: url("./PhraseSans.woff2") format("woff2");
}

.reading {
  font-family: "Phrase Sans", sans-serif;
  font-feature-settings: "calt" 1;
  font-kerning: normal;
  letter-spacing: normal;
  line-height: 1.65;
}
```

### Built-in OpenType Stylistic Sets

Switch annotation styles or filter phrase categories using pure CSS — no JavaScript required:

| OpenType Feature | Effect |
| --- | --- |
| `"calt" 1` (default) | 3-color wavy underlines (with monochrome fallback in non-COLR apps) |
| `"ss01" 1` | Crisp solid straight underlines |
| `"ss02" 1` | Soft translucent highlighter tint (light & dark mode friendly) |
| `"ss04" 1` | Hide Phrasal Verbs (blue) |
| `"ss05" 1` | Hide Idioms (purple) |
| `"ss06" 1` | Hide Expressions & Connectors (amber) |

```css
/* Example: translucent highlighter showing Idioms only */
.idioms-only {
  font-feature-settings: "calt" 1, "ss02" 1, "ss04" 1, "ss06" 1;
}
```

Chrome, Safari, and Firefox on macOS are tested references. Some apps disable contextual alternates, split phrases across line wraps, or fall back to monochrome underlines.

## How it works

Phrase Sans matches real English grammar inside a single static OpenType font without ligatures or cluster merging (cursor movement and text selection stay 1-to-1 character accurate):

1. **Verb inflections**: Matches *break / breaks / broke / broken / breaking the ice*, *pick / picks / picked / picking up*, *feel / feels / felt / feeling like*, while guarding against future-tense *going to* false alarms.
2. **Pronoun & possessive slots**: Matches *on my / your / his / her / its / our / their own*, *make up your mind*, *by himself*.
3. **Separable phrasal verbs (`@OBJ` 1-to-1 tagging)**: A 5-pass `GSUB calt` pipeline (`MatchLong` → `MarkObjPronouns` → `MatchSeparable` → `UntagObj` → `MatchShort` → `KeepContext`) matches *pick me / you / him / her / it / us / them / this / that up* in 3 length-bucketed passes, preserving exact 1-to-1 glyph clusters.
4. **Zero reflow**: All marked variants inherit Inter's original advance widths, `GPOS` kerning, and mark anchors — toggling styles or categories moves text by **0 px**.

| Metric | Value |
| --- | ---: |
| Curated English headwords | 8,811 |
| Total matched surface forms | 116,077 |
| Categories × styles | 3 × 3 |
| WOFF2 size | 726 KiB |
| HarfBuzz shaping speed (1,782 chars) | ~27 ms |

Read the spoken-English research behind the phrase lexicon at [lingodew.com/research/english-phrasal-verbs-multi-word-expressions-youtube](https://www.lingodew.com/research/english-phrasal-verbs-multi-word-expressions-youtube/).

## Build from source

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.12
uv pip install -r requirements.txt

# Compile dist/PhraseSans.ttf and dist/PhraseSans.woff2
.venv/bin/python build.py

# Run HarfBuzz shaping, kerning, boundary, and latency verification
.venv/bin/python eval/verify.py
```

## Credits

- **Base outlines**: [Inter Regular 4.1](https://github.com/rsms/inter) under the [SIL Open Font License 1.1](dist/OFL.txt).
- **Phrase lexicon**: Curated multi-word expressions from Wiktionary via kaikki.org (CC BY-SA 4.0) and verb inflections from ECDICT (MIT). See [ThirdPartyNotices.txt](dist/ThirdPartyNotices.txt).
- **Inspiration**: [Slop Sans](https://github.com/context-dot-dev/slopsans) by Context.dev.
