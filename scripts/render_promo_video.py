#!/usr/bin/env python3
"""Render a 24.5s 1080p 60fps launch promo video for Phrase Sans (lingodew.com/phrase-sans).

Inspired by Michael Chomsky's 24-second Slop Sans launch teaser:
  - Deterministic 60fps HTML5 + Canvas + REAL PhraseSans.woff2 rendering via Chrome
  - Custom synthesized 48kHz stereo tactile sound design (keyclicks, mouse clicks,
    glassy chime pops, whoosh transitions, and a subtle warm Rhodes synth bed)
  - Piped directly into ffmpeg H.264 yuv420p + AAC faststart MP4
"""

from __future__ import annotations

import base64
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DOCS = ROOT / "docs/assets/phrase-sans-promo.mp4"
OUT_DIST = ROOT / "dist/PhraseSans-Promo.mp4"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

WIDTH = 1920
HEIGHT = 1080
FPS = 60
DURATION = 23.6
SR = 48000

DEW_BODY = "M560 87C590 84 606 108 620 141C660 235 740 345 800 450C835 520 848 590 846 650C846 830 720 944 520 944C330 944 195 840 192 660C186 540 260 410 360 270C430 172 500 100 560 87Z"
DEW_BAND = "M170 715C300 835 420 852 520 852C650 852 770 800 870 672V960H170Z"


def synthesize_audio(out_wav: Path) -> None:
    """Synthesize a clean, tactile 48kHz stereo soundscape synced to every visual beat."""
    n_samples = int(DURATION * SR)
    audio = np.zeros((n_samples, 2), dtype=np.float64)
    rng = np.random.default_rng(42)

    def add_mono(t_start: float, sig: np.ndarray, pan: float = 0.0, gain: float = 1.0):
        idx = int(t_start * SR)
        if idx >= n_samples:
            return
        end = min(n_samples, idx + len(sig))
        seg = sig[: end - idx] * gain
        left_g = math.cos((pan + 1) * math.pi / 4)
        right_g = math.sin((pan + 1) * math.pi / 4)
        audio[idx:end, 0] += seg * left_g
        audio[idx:end, 1] += seg * right_g

    def soft_tone(freq: float, dur: float, attack: float = 0.008, harmonics=(1.0, 0.25, 0.08)):
        t = np.arange(int(dur * SR)) / SR
        sig = np.zeros_like(t)
        for h_i, amp in enumerate(harmonics, start=1):
            sig += amp * np.sin(2 * math.pi * freq * h_i * t)
        env = np.minimum(1.0, t / max(attack, 1e-4)) * np.exp(-t / (dur * 0.36))
        return sig * env

    def keyclick(pitch_mul: float = 1.0):
        dur = 0.042
        t = np.arange(int(dur * SR)) / SR
        body = np.sin(2 * math.pi * 240 * pitch_mul * t) * np.exp(-t / 0.006)
        snap = (rng.standard_normal(len(t)) * 0.45) * np.exp(-t / 0.0035)
        # simple 1-pole smoothing on noise
        snap = np.convolve(snap, [0.25, 0.5, 0.25], mode="same")
        ping = np.sin(2 * math.pi * 1850 * pitch_mul * t) * np.exp(-t / 0.004) * 0.35
        return (body * 0.55 + snap * 0.7 + ping)

    def mouse_click():
        dur = 0.035
        t = np.arange(int(dur * SR)) / SR
        sig = (
            np.sin(2 * math.pi * 950 * t) * np.exp(-t / 0.0025) * 0.5
            + np.sin(2 * math.pi * 2400 * t) * np.exp(-t / 0.0018) * 0.35
            + rng.standard_normal(len(t)) * np.exp(-t / 0.002) * 0.3
        )
        return sig

    def whoosh(dur: float = 0.24):
        """Clean musical sub-glide + silky harmonic shimmer (no breathy white noise)."""
        n = int(dur * SR)
        t = np.arange(n) / SR
        env = np.sin(math.pi * (t / dur)) ** 2
        freq = 110.0 + 190.0 * (t / dur)
        phase = 2 * math.pi * np.cumsum(freq) / SR
        sub = np.sin(phase) * env * 0.28
        shimmer = np.sin(phase * 3.0) * env * 0.06
        return sub + shimmer

    # 1. Warm understated minimalist pad bed (C major 9 -> F major 7 -> A minor 9 -> C major 9)
    chords = [
        (0.0, 3.6, [261.63, 329.63, 392.00, 493.88]),       # Cmaj7
        (3.6, 6.1, [220.00, 261.63, 329.63, 392.00, 493.88]),  # Am9 (rich reveal)
        (6.1, 12.5, [174.61, 261.63, 329.63, 392.00]),      # Fmaj9
        (12.5, 15.7, [196.00, 293.66, 329.63, 392.00]),     # G6
        (15.7, 20.1, [220.00, 329.63, 392.00, 493.88]),     # Am9
        (20.1, 23.6, [130.81, 261.63, 329.63, 392.00, 587.33]),  # Cmaj9 warm resolve
    ]
    for t0, t1, freqs in chords:
        dur = t1 - t0 + 0.35
        n = int(dur * SR)
        t = np.arange(n) / SR
        pad = np.zeros(n)
        for fi, f in enumerate(freqs):
            detune = 1.0 + (fi - 1.5) * 0.0012
            pad += np.sin(2 * math.pi * f * detune * t) * 0.22
            pad += np.sin(2 * math.pi * f * 2 * detune * t) * 0.04
        fade_in = np.minimum(1.0, t / 0.18)
        fade_out = np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.5))
        add_mono(t0, pad * fade_in * fade_out, pan=0.0, gain=0.14)

    # 2. Beat 1: Immediate opening triad + category legend chimes
    for dt, f, p in [(0.12, 523.25, -0.25), (0.36, 659.25, 0.0), (0.60, 783.99, 0.25)]:
        add_mono(dt, soft_tone(f, 0.55, attack=0.006), pan=p, gain=0.15)
    for dt, f, p in [(1.25, 587.33, -0.3), (1.42, 783.99, 0.0), (1.59, 987.77, 0.3)]:
        add_mono(dt, soft_tone(f, 0.45, attack=0.006), pan=p, gain=0.13)

    # 3. Scene transitions (clean sub-glide + shimmer)
    for ct in (3.52, 6.02, 12.42, 15.62, 20.02):
        add_mono(ct, whoosh(0.24), pan=0.0, gain=0.24)
    # Brand reveal warm chord bell
    for dt, f in [(3.62, 523.25), (3.68, 659.25), (3.74, 783.99), (3.80, 987.77)]:
        add_mono(dt, soft_tone(f, 0.9, attack=0.01), pan=0.0, gain=0.13)

    # 4. Beat 3: macOS dropdown click + Phrase Sans selection + style switches
    add_mono(7.35, mouse_click(), pan=-0.25, gain=0.36)   # open dropdown
    add_mono(8.90, mouse_click(), pan=-0.15, gain=0.40)   # select Phrase Sans
    # Instant 3-color sparkle triad when Phrase Sans activates!
    for dt, f, p in [(8.94, 587.33, -0.3), (9.02, 783.99, 0.0), (9.10, 1046.5, 0.3)]:
        add_mono(dt, soft_tone(f, 0.65, attack=0.005), pan=p, gain=0.16)
    # Style toggles: Solid (10.30s) & Highlight (11.25s)
    add_mono(10.28, mouse_click(), pan=0.1, gain=0.30)
    add_mono(10.31, soft_tone(659.25, 0.32, attack=0.005), pan=0.1, gain=0.13)
    add_mono(11.22, mouse_click(), pan=0.2, gain=0.30)
    add_mono(11.25, soft_tone(880.0, 0.42, attack=0.005), pan=0.2, gain=0.15)

    # 5. Beat 4: 3 big stats pop in
    for st, f, p in [(12.80, 523.25, -0.35), (13.12, 659.25, 0.0), (13.44, 783.99, 0.35)]:
        add_mono(st, soft_tone(f, 0.50, attack=0.005), pan=p, gain=0.15)

    # 6. Beat 5: "She picked it up" -> typing "stairs." + ascending stair chime!
    add_mono(15.82, soft_tone(587.33, 0.45, attack=0.006), pan=0.0, gain=0.12)
    ext = "stairs."
    for i in range(len(ext)):
        kt = 17.12 + i * 0.115
        add_mono(kt, keyclick(0.95 + i * 0.04), pan=-0.1 + i * 0.04, gain=0.34)
    # Word-boundary clear sparkle arpeggio (as stairs rise!)
    for i, f in enumerate([523.25, 659.25, 783.99, 1046.5, 1318.5]):
        add_mono(17.22 + i * 0.085, soft_tone(f, 0.55, attack=0.006), pan=-0.3 + i * 0.15, gain=0.12)

    # 7. Beat 6: Closing card warm resolve chime
    for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
        add_mono(20.22 + i * 0.06, soft_tone(f, 1.5, attack=0.012), pan=-0.15 + i * 0.1, gain=0.13)

    # Master soft limiting & clean fade-out
    tail = int(0.8 * SR)
    audio[-tail:, :] *= np.linspace(1.0, 0.0, tail)[:, None]
    peak = np.max(np.abs(audio))
    if peak > 0.85:
        audio *= 0.85 / peak
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def build_html(woff2_b64: str, nunito_b64: str, hanken_b64: str) -> str:
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
@font-face {{
  font-family: "Phrase Sans";
  src: url("data:font/woff2;base64,{woff2_b64}") format("woff2");
  font-weight: 400;
}}
@font-face {{
  font-family: "NunitoVar";
  src: url("data:font/ttf;base64,{nunito_b64}") format("truetype");
  font-weight: 400 900;
}}
@font-face {{
  font-family: "HankenVar";
  src: url("data:font/ttf;base64,{hanken_b64}") format("truetype");
  font-weight: 400 900;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 1920px;
  height: 1080px;
  overflow: hidden;
  background: #f6f4ee;
  color: #111318;
  font-family: "HankenVar", -apple-system, BlinkMacSystemFont, sans-serif;
  -webkit-font-smoothing: antialiased;
}}
.scene {{
  position: absolute;
  inset: 0;
  display: none;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}}
.scene.active {{ display: flex; }}

/* --- Scene 1: Kinetic Hook (Cream) --- */
#s1 {{
  background: #f6f4ee;
  flex-direction: column;
}}
.hook-box {{
  width: 1620px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
}}
.hook-line {{
  font-size: 108px;
  font-weight: 800;
  letter-spacing: -0.04em;
  line-height: 1.18;
  color: #111318;
  white-space: nowrap;
}}
.hook-span {{
  display: inline-block;
  position: relative;
}}
.hook-wave {{
  position: absolute;
  left: 0;
  bottom: -26px;
  overflow: visible;
}}
.hook-pills {{
  margin-top: 68px;
  display: flex;
  align-items: center;
  gap: 20px;
}}
.hook-pill {{
  display: inline-flex;
  align-items: center;
  gap: 11px;
  padding: 12px 24px;
  border-radius: 999px;
  background: #ffffff;
  border: 1.5px solid #e4e0d5;
  font-size: 26px;
  font-weight: 700;
  color: #2f3542;
  box-shadow: 0 4px 16px rgba(17, 19, 24, 0.04);
}}
.hook-pill i {{
  width: 13px;
  height: 13px;
  border-radius: 50%;
  display: inline-block;
}}

/* --- Scene 2: Brand Reveal (Cobalt Blue + Flowing Contours) --- */
#s2 {{
  background: #1b84f6;
  flex-direction: column;
}}
#s2 canvas, #s6 canvas, #s5 canvas {{
  position: absolute;
  inset: 0;
  width: 1920px;
  height: 1080px;
  pointer-events: none;
}}
.reveal-center {{
  position: relative;
  z-index: 2;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20px;
}}
.reveal-title {{
  font-size: 176px;
  font-weight: 800;
  letter-spacing: -0.045em;
  color: #0b1224;
  line-height: 1;
}}
.reveal-sub {{
  font-size: 46px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: rgba(11, 18, 36, 0.86);
}}

/* --- Scene 3: macOS Font Switcher Mockup --- */
#s3 {{
  background: radial-gradient(ellipse at center, #1c2230 0%, #090b10 72%, #040507 100%);
  flex-direction: column;
}}
.doc-card {{
  position: relative;
  width: 1420px;
  height: 760px;
  border-radius: 28px;
  background: #ffffff;
  box-shadow: 0 40px 120px rgba(0, 0, 0, 0.65), 0 0 0 1px rgba(255, 255, 255, 0.08);
  padding: 64px 90px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}}
.doc-top {{
  display: flex;
  align-items: center;
  justify-content: space-between;
}}
.font-select-wrap {{
  position: relative;
}}
.font-pill {{
  display: inline-flex;
  align-items: center;
  gap: 18px;
  padding: 16px 26px;
  border-radius: 14px;
  background: #f3f4f7;
  border: 1.5px solid #e2e5ec;
  font-size: 28px;
  font-weight: 600;
  color: #16181d;
  min-width: 280px;
}}
.font-pill .aa {{
  color: #8a909e;
  font-weight: 500;
}}
.font-pill .chev {{
  margin-left: auto;
  color: #6b7280;
  font-size: 22px;
}}
.dropdown {{
  position: absolute;
  top: 76px;
  left: 0;
  width: 310px;
  background: #ffffff;
  border-radius: 16px;
  border: 1.5px solid #e2e5ec;
  box-shadow: 0 22px 60px rgba(15, 23, 42, 0.18);
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  z-index: 10;
  opacity: 0;
  transform: translateY(-8px) scale(0.97);
  transform-origin: top left;
}}
.dd-item {{
  padding: 14px 18px;
  border-radius: 10px;
  font-size: 26px;
  font-weight: 500;
  color: #1f2430;
  display: flex;
  align-items: center;
  justify-content: space-between;
}}
.dd-item.hovered {{
  background: #1b84f6;
  color: #ffffff;
}}
.doc-body {{
  margin: auto 0;
  padding: 12px 0;
  font-size: 72px;
  line-height: 1.48;
  letter-spacing: -0.015em;
  color: #14171f;
  white-space: pre-line;
}}
.doc-body.arial {{
  font-family: Arial, Helvetica, sans-serif;
}}
.doc-body.phrasesans {{
  font-family: "Phrase Sans", sans-serif;
  font-kerning: normal;
}}
.sel-bg {{
  background: rgba(164, 206, 255, 0.72);
  border-radius: 6px;
  padding: 2px 6px;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}}
.doc-bottom {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-top: 1.5px solid #eef0f4;
  padding-top: 24px;
}}
.mini-legend {{
  display: flex;
  align-items: center;
  gap: 24px;
  font-size: 22px;
  font-weight: 600;
  color: #525866;
}}
.mini-legend span {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
}}
.mini-legend i {{
  width: 13px;
  height: 13px;
  border-radius: 50%;
  display: inline-block;
}}
.mode-pills {{
  display: flex;
  gap: 8px;
  background: #f3f4f7;
  padding: 6px;
  border-radius: 999px;
}}
.mode-pill {{
  padding: 9px 20px;
  border-radius: 999px;
  font-size: 22px;
  font-weight: 600;
  color: #525866;
}}
.mode-pill.active {{
  background: #16181d;
  color: #ffffff;
}}
.s3-caption {{
  margin-top: 30px;
  font-size: 30px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.68);
  letter-spacing: -0.01em;
}}
#cursor {{
  position: absolute;
  z-index: 50;
  width: 44px;
  height: 44px;
  pointer-events: none;
  filter: drop-shadow(0 6px 10px rgba(0, 0, 0, 0.35));
}}

/* --- Scene 4: Big-Number OpenType Spec Slide --- */
#s4 {{
  background: #f6f4ee;
  flex-direction: column;
  gap: 72px;
}}
.s4-heading {{
  font-size: 74px;
  font-weight: 800;
  letter-spacing: -0.035em;
  color: #111318;
}}
.s4-grid {{
  display: flex;
  align-items: baseline;
  justify-content: center;
  gap: 120px;
}}
.s4-col {{
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}}
.s4-num {{
  font-size: 152px;
  font-weight: 800;
  letter-spacing: -0.05em;
  line-height: 1;
}}
.s4-label {{
  font-size: 34px;
  font-weight: 600;
  color: #3f4552;
}}
.s4-foot {{
  font-size: 30px;
  font-weight: 600;
  color: #6b7280;
  letter-spacing: -0.01em;
}}

/* --- Scene 5: Interactive Word-Boundary Punchline --- */
#s5 {{
  background: #f6f4ee;
  flex-direction: column;
}}
.s5-text-wrap {{
  position: relative;
  z-index: 3;
  transform: translateY(-48px);
  font-family: "Phrase Sans", sans-serif;
  font-kerning: normal;
  font-feature-settings: "calt" 1;
  font-size: 110px;
  letter-spacing: -0.02em;
  color: #111318;
  white-space: pre;
}}
.s5-caret {{
  display: inline-block;
  width: 5px;
  height: 1.04em;
  background: #1b84f6;
  vertical-align: -0.15em;
  margin-left: 3px;
  border-radius: 3px;
}}
.s5-sub {{
  position: relative;
  z-index: 3;
  margin-top: 28px;
  font-size: 30px;
  font-weight: 600;
  color: #6b7280;
  opacity: 0;
}}

/* --- Scene 6: Closing CTA Card (Black + 3-Color Flowing Contours) --- */
#s6 {{
  background: #0a0c12;
  flex-direction: column;
}}
.s6-center {{
  position: relative;
  z-index: 3;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 24px;
  text-align: center;
}}
.s6-brand {{
  display: inline-flex;
  align-items: center;
  gap: 16px;
  padding: 10px 24px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  border: 1.5px solid rgba(255, 255, 255, 0.14);
  color: #dce6f5;
  font-family: "NunitoVar", sans-serif;
  font-size: 30px;
  font-weight: 800;
}}
.s6-title {{
  font-size: 176px;
  font-weight: 800;
  letter-spacing: -0.045em;
  color: #ffffff;
  line-height: 1;
}}
.s6-url {{
  font-size: 56px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #60b8ff;
}}
.s6-repo {{
  font-size: 28px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.55);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}}
</style>
</head>
<body>

<!-- SCENE 1: Immediate Thumbnail-Ready Hook -->
<section class="scene active" id="s1">
  <div class="hook-box">
    <div class="hook-line" id="h1">A font that automatically</div>
    <div class="hook-line">
      <span id="h2" class="hook-span">highlights</span>&nbsp;<span id="h3" class="hook-span">English phrases.<svg class="hook-wave" id="hookWave" width="820" height="44" viewBox="0 0 820 44" fill="none">
          <path id="hwB" stroke="#1b84f6" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
          <path id="hwP" stroke="#9333ea" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
          <path id="hwA" stroke="#e58600" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
        </svg></span>
    </div>
    <div class="hook-pills">
      <span class="hook-pill" id="hp1"><i style="background:#1b84f6"></i>Phrasal Verbs</span>
      <span class="hook-pill" id="hp2"><i style="background:#9333ea"></i>Idioms</span>
      <span class="hook-pill" id="hp3"><i style="background:#e58600"></i>Expressions</span>
    </div>
  </div>
</section>

<!-- SCENE 2: Brand Reveal -->
<section class="scene" id="s2">
  <canvas id="c2" width="1920" height="1080"></canvas>
  <div class="reveal-center" id="s2Content">
    <div class="reveal-title">Phrase Sans</div>
    <div class="reveal-sub" id="s2Sub">The font that highlights English phrases.</div>
  </div>
</section>

<!-- SCENE 3: macOS Font Switcher UI -->
<section class="scene" id="s3">
  <div class="doc-card" id="docCard">
    <div class="doc-top">
      <div class="font-select-wrap">
        <div class="font-pill" id="fontPill">
          <span class="aa">Aa</span>
          <span id="fontLabel">Arial</span>
          <span class="chev">▾</span>
        </div>
        <div class="dropdown" id="dropdown">
          <div class="dd-item" id="ddArial">Arial</div>
          <div class="dd-item" id="ddPhrase">Phrase Sans</div>
          <div class="dd-item" id="ddTimes">Times New Roman</div>
        </div>
      </div>
      <div style="font-size:22px;color:#8a909e;font-weight:600" id="s3CssPill">Plain text</div>
    </div>

    <div class="doc-body arial" id="docBody"><span class="sel-bg" id="docSel">On my own, I broke the ice
and figured it out right away.</span></div>

    <div class="doc-bottom">
      <div class="mini-legend">
        <span><i style="background:#1b84f6"></i>Phrasal Verbs</span>
        <span><i style="background:#9333ea"></i>Idioms</span>
        <span><i style="background:#e58600"></i>Expressions</span>
      </div>
      <div class="mode-pills" id="modePills">
        <div class="mode-pill active" id="mpWave">Wavy</div>
        <div class="mode-pill" id="mpSolid">Solid</div>
        <div class="mode-pill" id="mpHl">Highlight</div>
      </div>
    </div>

    <svg id="cursor" viewBox="0 0 32 32" fill="none">
      <path d="M5 3L26 16.5L16.2 18.6L21.5 28L17.4 30.2L12.1 20.8L6 27V3Z" fill="#111318" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/>
    </svg>
  </div>
  <div class="s3-caption" id="s3Cap">Select Phrase Sans — automatic 3-color highlights, zero JavaScript.</div>
</section>

<!-- SCENE 4: Big Numbers -->
<section class="scene" id="s4">
  <div class="s4-heading" id="s4Head">Built straight into OpenType</div>
  <div class="s4-grid">
    <div class="s4-col" id="stat1">
      <div class="s4-num" style="color:#1b84f6" id="num1">8,811</div>
      <div class="s4-label">English phrases</div>
    </div>
    <div class="s4-col" id="stat2">
      <div class="s4-num" style="color:#9333ea" id="num2">116K+</div>
      <div class="s4-label">Inflected &amp; separable forms</div>
    </div>
    <div class="s4-col" id="stat3">
      <div class="s4-num" style="color:#e58600" id="num3">0 KB</div>
      <div class="s4-label">JavaScript required</div>
    </div>
  </div>
  <div class="s4-foot" id="s4Foot">Phrasal Verbs · Idioms · Expressions · 726 KB WOFF2</div>
</section>

<!-- SCENE 5: Word Boundary Punchline + Rising Geometric Stairs & Particles -->
<section class="scene" id="s5">
  <canvas id="c5" width="1920" height="1080"></canvas>
  <div class="s5-text-wrap" id="s5Text"></div>
  <div class="s5-sub" id="s5Sub">Real OpenType word-boundary matching — clears the instant a word changes.</div>
</section>

<!-- SCENE 6: Closing CTA -->
<section class="scene" id="s6">
  <canvas id="c6" width="1920" height="1080"></canvas>
  <div class="s6-center" id="s6Content">
    <div class="s6-brand">
      <svg width="34" height="34" viewBox="70 66 900 900">
        <defs><clipPath id="dc"><path d="{DEW_BODY}"/></clipPath></defs>
        <path d="{DEW_BODY}" fill="#5bb8e7"/>
        <path d="{DEW_BAND}" fill="#2a8dbf" clip-path="url(#dc)"/>
        <ellipse cx="365" cy="578" rx="40" ry="54" fill="#1b5b84"/>
        <circle cx="356" cy="553" r="15" fill="#fff"/>
        <g fill="none" stroke="#1b5b84" stroke-width="20" stroke-linecap="round">
          <path d="M604 596C625 562 667 562 688 596"/>
          <path d="M459 668C486 693 516 690 530 659"/>
        </g>
      </svg>
      <span>LingoDew</span>
    </div>
    <div class="s6-title">Phrase Sans</div>
    <div class="s6-url">lingodew.com/phrase-sans</div>
    <div class="s6-repo">github.com/lingodew/phrase-sans</div>
  </div>
</section>

<script>
const easeOut = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
const easeInOut = (x) => {{
  const t = Math.max(0, Math.min(1, x));
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}};
const lerp = (a, b, t) => a + (b - a) * t;

// Build smooth 3-segment flowing squiggle SVG path sized to the EXACT rendered width of "English phrases."
function buildWavePath(x0, x1, yMid, amp, phase) {{
  const samples = 48;
  const freq = (Math.PI * 2) / 46;
  let d = "";
  for (let i = 0; i <= samples; i++) {{
    const x = x0 + ((x1 - x0) * i) / samples;
    const y = yMid + Math.sin(x * freq + phase) * amp;
    d += (i === 0 ? "M " : " L ") + x.toFixed(1) + " " + y.toFixed(1);
  }}
  return d;
}}
const hwSvg = document.getElementById("hookWave");
const hwB = document.getElementById("hwB");
const hwP = document.getElementById("hwP");
const hwA = document.getElementById("hwA");
const h3El = document.getElementById("h3");
let waveSeg = 260;
window.__initWave = () => {{
  const rawW = Math.round(h3El.getBoundingClientRect().width) || 780;
  waveSeg = rawW / 3;
  hwSvg.setAttribute("width", String(rawW));
  hwSvg.setAttribute("viewBox", `0 0 ${{rawW}} 44`);
  window.__drawHookWave(0);
}};
window.__drawHookWave = (phase) => {{
  hwB.setAttribute("d", buildWavePath(0, waveSeg, 22, 8.5, phase));
  hwP.setAttribute("d", buildWavePath(waveSeg, waveSeg * 2, 22, 8.5, phase));
  hwA.setAttribute("d", buildWavePath(waveSeg * 2, waveSeg * 3, 22, 8.5, phase));
}};
window.__initWave();

// Draw topographic wave contours (used in Scene 2 and Scene 6)
function drawContours(canvasId, t, colors) {{
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 1920, 1080);
  const lines = 22;
  for (let edge = 0; edge < 2; edge++) {{
    const isTop = edge === 0;
    for (let i = 0; i < lines; i++) {{
      const frac = i / lines;
      ctx.beginPath();
      const baseY = isTop ? -40 + i * 15 : 1120 - i * 15;
      for (let x = -20; x <= 1940; x += 24) {{
        const phase = x * 0.0028 + t * (isTop ? 1.15 : -1.05) + i * 0.085;
        const wave =
          Math.sin(phase) * (58 + i * 2.4) +
          Math.cos(x * 0.0052 - t * 0.8 + i * 0.12) * 26;
        const y = baseY + wave;
        if (x === -20) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      ctx.strokeStyle = colors[i % colors.length];
      ctx.globalAlpha = 0.25 + (1 - frac) * 0.58;
      ctx.lineWidth = 2.4;
      ctx.stroke();
    }}
  }}
  ctx.globalAlpha = 1;
}}

// Deterministic particle seeds for Scene 5 rising stairs + colorful ink sparks
const particles = Array.from({{ length: 190 }}, (_, i) => {{
  const s = (k) => {{
    const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453;
    return v - Math.floor(v);
  }};
  const colors = ["#1b84f6", "#9333ea", "#e58600", "#38bdf8", "#c084fc"];
  return {{
    x: s(1) * 1920,
    delay: s(2) * 0.45,
    speed: 140 + s(3) * 260,
    drift: (s(4) - 0.5) * 90,
    r: 2.5 + s(5) * 5.2,
    color: colors[i % colors.length],
    alpha: 0.35 + s(6) * 0.55,
  }};
}});

function drawStairsScene(dt) {{
  const canvas = document.getElementById("c5");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 1920, 1080);
  if (dt <= 0) return;

  // 3 layered minimalist translucent rising staircases along the bottom
  const layers = [
    {{ color: "rgba(27, 132, 246, 0.13)", steps: 9, maxH: 270, delay: 0.0, offsetX: -40 }},
    {{ color: "rgba(147, 51, 234, 0.14)", steps: 8, maxH: 225, delay: 0.12, offsetX: 140 }},
    {{ color: "rgba(229, 134, 0, 0.16)", steps: 7, maxH: 170, delay: 0.22, offsetX: 340 }},
  ];
  for (const L of layers) {{
    const p = easeOut((dt - L.delay) / 0.85);
    if (p <= 0) continue;
    ctx.beginPath();
    ctx.moveTo(0, 1080);
    const stepW = (1920 - L.offsetX) / L.steps;
    let curY = 1080;
    for (let s = 0; s < L.steps; s++) {{
      const sx = L.offsetX + s * stepW;
      const targetH = ((s + 1) / L.steps) * L.maxH * p;
      const sy = 1080 - targetH;
      ctx.lineTo(Math.max(0, sx), curY);
      ctx.lineTo(Math.max(0, sx), sy);
      ctx.lineTo(sx + stepW, sy);
      curY = sy;
    }}
    ctx.lineTo(1920, 1080);
    ctx.closePath();
    ctx.fillStyle = L.color;
    ctx.fill();
  }}

  // Sparkling particles drifting upward as "upstairs." clears the underline
  for (const pt of particles) {{
    const age = dt - pt.delay;
    if (age <= 0) continue;
    const y = 1060 - age * pt.speed * 0.75;
    const x = pt.x + Math.sin(age * 3.0 + pt.x) * 18 + pt.drift * age * 0.35;
    const fade = Math.max(0, Math.min(1, age * 4)) * Math.max(0, 1 - Math.max(0, (980 - y) / 520));
    if (fade <= 0.01) continue;
    ctx.globalAlpha = pt.alpha * fade;
    ctx.fillStyle = pt.color;
    ctx.beginPath();
    ctx.arc(x, y, pt.r, 0, Math.PI * 2);
    ctx.fill();
  }}
  ctx.globalAlpha = 1;
}}

const scenes = ["s1", "s2", "s3", "s4", "s5", "s6"].map((id) => document.getElementById(id));
function showScene(idx) {{
  scenes.forEach((el, i) => el.classList.toggle("active", i === idx));
}}

const h1 = document.getElementById("h1");
const h2 = document.getElementById("h2");
const h3 = document.getElementById("h3");
const s2Content = document.getElementById("s2Content");
const s2Sub = document.getElementById("s2Sub");
const fontLabel = document.getElementById("fontLabel");
const dropdown = document.getElementById("dropdown");
const ddArial = document.getElementById("ddArial");
const ddPhrase = document.getElementById("ddPhrase");
const docBody = document.getElementById("docBody");
const docSel = document.getElementById("docSel");
const cursor = document.getElementById("cursor");
const s3CssPill = document.getElementById("s3CssPill");
const mpWave = document.getElementById("mpWave");
const mpSolid = document.getElementById("mpSolid");
const mpHl = document.getElementById("mpHl");
const s4Head = document.getElementById("s4Head");
const stat1 = document.getElementById("stat1");
const stat2 = document.getElementById("stat2");
const stat3 = document.getElementById("stat3");
const num1 = document.getElementById("num1");
const num2 = document.getElementById("num2");
const s4Foot = document.getElementById("s4Foot");
const s5Text = document.getElementById("s5Text");
const s5Sub = document.getElementById("s5Sub");
const s6Content = document.getElementById("s6Content");

const hp1 = document.getElementById("hp1");
const hp2 = document.getElementById("hp2");
const hp3 = document.getElementById("hp3");

window.__setTime = (t) => {{
  // === SCENE 1: 0.0 -> 3.6s (Full headline + 3-color wave ALREADY crisp at Frame 0!) ===
  if (t < 3.6) {{
    showScene(0);
    // Keep headline 100% visible from Frame 0 so unplayed thumbnails are never blank
    const scale = 1.0 + 0.018 * easeInOut(t / 3.6);
    h1.style.opacity = "1";
    h1.style.transform = `scale(${{scale}})`;
    h2.style.opacity = "1";
    h3.style.opacity = "1";
    // Continuously ripple the 3-color wave smoothly across the opening
    window.__drawHookWave(-t * 5.2);
    // Category pills appear gracefully (already lightly present or popping in smoothly)
    const p1 = t === 0 ? 1 : easeOut((t - 1.15) / 0.38);
    const p2 = t === 0 ? 1 : easeOut((t - 1.32) / 0.38);
    const p3 = t === 0 ? 1 : easeOut((t - 1.49) / 0.38);
    // Actually keep pills softly visible from frame 0 (0.85 -> 1.0 lift at 1.2s) for an even richer poster!
    for (const [el, dtPill] of [[hp1, t - 1.15], [hp2, t - 1.32], [hp3, t - 1.49]]) {{
      const lift = dtPill > 0 ? Math.sin(Math.min(1, dtPill / 0.45) * Math.PI) * -8 : 0;
      el.style.opacity = "1";
      el.style.transform = `translateY(${{lift.toFixed(2)}}px)`;
    }}
    return;
  }}

  // === SCENE 2: 3.6 -> 6.1s ===
  if (t < 6.1) {{
    showScene(1);
    const dt = t - 3.6;
    drawContours("c2", dt, ["#0a132a", "#0d1b3d", "#071024"]);
    const pt = easeOut(dt / 0.42);
    const ps = easeOut((dt - 0.42) / 0.45);
    s2Content.style.opacity = pt;
    s2Content.style.transform = `scale(${{0.93 + 0.07 * pt}})`;
    s2Sub.style.opacity = ps;
    s2Sub.style.transform = `translateY(${{(1 - ps) * 18}}px)`;
    return;
  }}

  // === SCENE 3: 6.1 -> 12.5s ===
  if (t < 12.5) {{
    showScene(2);
    const dt = t - 6.1;
    const isSelected = dt < 2.85;
    const ddOpen = dt >= 1.25 && dt < 2.85;
    const hoverPhrase = dt >= 1.90 && dt < 2.85;

    // Cursor waypoints inside .doc-card (1420x760)
    let cx = 560, cy = 360;
    if (dt < 1.25) {{
      const p = easeInOut((dt - 0.25) / 0.92);
      cx = lerp(560, 240, p);
      cy = lerp(370, 96, p);
    }} else if (dt < 2.85) {{
      const p = easeInOut((dt - 1.38) / 0.65);
      cx = lerp(240, 225, p);
      cy = lerp(96, 224, p);
    }} else if (dt < 4.20) {{
      const p = easeInOut((dt - 3.30) / 0.80);
      cx = lerp(225, 1140, p);
      cy = lerp(224, 668, p);
    }} else if (dt < 5.15) {{
      const p = easeInOut((dt - 4.45) / 0.62);
      cx = lerp(1140, 1255, p);
      cy = lerp(668, 668, p);
    }} else {{
      cx = 1255;
      cy = 668;
    }}
    cursor.style.left = `${{cx}}px`;
    cursor.style.top = `${{cy}}px`;

    // Dropdown visibility
    const ddProg = ddOpen ? easeOut((dt - 1.25) / 0.16) : 0;
    dropdown.style.opacity = ddProg;
    dropdown.style.transform = `translateY(${{(1 - ddProg) * -10}}px) scale(${{0.97 + 0.03 * ddProg}})`;
    ddArial.classList.toggle("hovered", ddOpen && !hoverPhrase);
    ddPhrase.classList.toggle("hovered", hoverPhrase);

    // Font & stylistic sets
    if (isSelected) {{
      fontLabel.textContent = "Arial";
      docBody.className = "doc-body arial";
      docBody.style.fontFeatureSettings = '"calt" 0';
      docSel.className = "sel-bg";
      s3CssPill.textContent = "font-family: Arial";
      mpWave.className = "mode-pill active";
      mpSolid.className = "mode-pill";
      mpHl.className = "mode-pill";
    }} else {{
      fontLabel.textContent = "Phrase Sans";
      docBody.className = "doc-body phrasesans";
      docSel.className = "";
      if (dt >= 5.15) {{
        docBody.style.fontFeatureSettings = '"calt" 1, "ss02" 1';
        s3CssPill.textContent = 'font-feature-settings: "calt" 1, "ss02" 1';
        mpWave.className = "mode-pill";
        mpSolid.className = "mode-pill";
        mpHl.className = "mode-pill active";
      }} else if (dt >= 4.20) {{
        docBody.style.fontFeatureSettings = '"calt" 1, "ss01" 1';
        s3CssPill.textContent = 'font-feature-settings: "calt" 1, "ss01" 1';
        mpWave.className = "mode-pill";
        mpSolid.className = "mode-pill active";
        mpHl.className = "mode-pill";
      }} else {{
        docBody.style.fontFeatureSettings = '"calt" 1';
        s3CssPill.textContent = 'font-feature-settings: "calt" 1';
        mpWave.className = "mode-pill active";
        mpSolid.className = "mode-pill";
        mpHl.className = "mode-pill";
      }}
    }}
    return;
  }}

  // === SCENE 4: 12.5 -> 15.7s ===
  if (t < 15.7) {{
    showScene(3);
    const dt = t - 12.5;
    const ph = easeOut(dt / 0.35);
    s4Head.style.opacity = ph;
    s4Head.style.transform = `translateY(${{(1 - ph) * 20}}px)`;

    const p1 = easeOut((dt - 0.22) / 0.55);
    const p2 = easeOut((dt - 0.52) / 0.55);
    const p3 = easeOut((dt - 0.82) / 0.55);
    const pf = easeOut((dt - 1.15) / 0.45);

    for (const [el, p] of [[stat1, p1], [stat2, p2], [stat3, p3]]) {{
      el.style.opacity = p;
      el.style.transform = `translateY(${{(1 - p) * 28}}px)`;
    }}
    num1.textContent = Math.round(8811 * p1).toLocaleString("en-US");
    num2.textContent = `${{Math.round(116 * p2)}}K+`;
    s4Foot.style.opacity = pf;
    return;
  }}

  // === SCENE 5: 15.7 -> 20.1s ===
  if (t < 20.1) {{
    showScene(4);
    const dt = t - 15.7;
    const base = "She picked it up";
    const ext = "stairs.";
    let shown = base;
    let stairAge = 0;
    if (dt >= 1.42) {{
      const k = Math.min(ext.length, Math.floor((dt - 1.42) / 0.115) + 1);
      shown = base + ext.slice(0, k);
      stairAge = dt - 1.44;
    }}
    const blink = dt >= 1.42 && dt < 2.25 ? true : Math.floor(t * 2.2) % 2 === 0;
    s5Text.textContent = shown;
    if (blink) {{
      const c = document.createElement("span");
      c.className = "s5-caret";
      s5Text.appendChild(c);
    }}
    s5Sub.style.opacity = easeOut((dt - 2.05) / 0.45);
    drawStairsScene(stairAge);
    return;
  }}

  // === SCENE 6: 20.1 -> 23.6s ===
  showScene(5);
  const dt = t - 20.1;
  drawContours("c6", dt, ["#1b84f6", "#9333ea", "#e58600"]);
  const p = easeOut(dt / 0.48);
  s6Content.style.opacity = p;
  s6Content.style.transform = `scale(${{0.94 + 0.06 * p}})`;
}};
</script>
</body>
</html>"""


def main() -> None:
    OUT_DOCS.parent.mkdir(parents=True, exist_ok=True)
    OUT_DIST.parent.mkdir(parents=True, exist_ok=True)

    woff2_b64 = base64.b64encode((ROOT / "dist/PhraseSans.woff2").read_bytes()).decode("ascii")
    nunito_b64 = base64.b64encode(
        Path("/Users/sha/Desktop/github/lingodew/apps/mobile/assets/fonts/Nunito-Variable.ttf").read_bytes()
    ).decode("ascii")
    hanken_b64 = base64.b64encode(
        Path("/Users/sha/Desktop/github/lingodew/apps/mobile/assets/fonts/HankenGrotesk-Variable.ttf").read_bytes()
    ).decode("ascii")

    html = build_html(woff2_b64, nunito_b64, hanken_b64)
    total_frames = int(round(DURATION * FPS))

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        wav_path = tmp_dir / "audio.wav"
        synthesize_audio(wav_path)
        print(f"Synthesized 48kHz stereo audio ({wav_path.stat().st_size / 1024:.1f} KiB)")

        # Pipe raw JPEG frames straight from Chrome CDP into ffmpeg stdin — fast & zero disk bloat!
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loglevel", "error",
            "-f", "jpeg_pipe",
            "-framerate", str(FPS),
            "-i", "pipe:0",
            "-i", str(wav_path),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "17",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            "-shortest",
            str(OUT_DOCS),
        ]
        proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None and proc.stderr is not None

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=CHROME,
                headless=True,
                args=[f"--window-size={WIDTH},{HEIGHT}"],
            )
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            page.set_content(html, wait_until="load")
            page.evaluate("document.fonts.ready")
            page.evaluate("window.__initWave()")
            cdp = page.context.new_cdp_session(page)
            cdp.send(
                "Emulation.setDeviceMetricsOverride",
                {"width": WIDTH, "height": HEIGHT, "deviceScaleFactor": 1, "mobile": False},
            )
            clip = {"x": 0, "y": 0, "width": WIDTH, "height": HEIGHT, "scale": 1}

            try:
                for idx in range(total_frames):
                    t = idx / FPS
                    page.evaluate(f"window.__setTime({t:.5f})")
                    res = cdp.send(
                        "Page.captureScreenshot",
                        {"format": "jpeg", "quality": 95, "clip": clip},
                    )
                    proc.stdin.write(base64.b64decode(res["data"]))
                    if (idx + 1) % 300 == 0 or idx + 1 == total_frames:
                        print(f"  Rendered {idx + 1}/{total_frames} frames ({(idx + 1) / total_frames * 100:.0f}%)", flush=True)
            except BrokenPipeError:
                err = proc.stderr.read().decode("utf-8", errors="ignore")
                raise RuntimeError(f"ffmpeg exited early:\n{err}") from None
            finally:
                browser.close()

        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore")
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed ({ret}):\n{stderr}")

    OUT_DIST.write_bytes(OUT_DOCS.read_bytes())
    print(
        f"Saved launch promo video: {OUT_DOCS} "
        f"({OUT_DOCS.stat().st_size / 1024 / 1024:.2f} MiB, {DURATION}s @ {FPS}fps 1080p)"
    )


if __name__ == "__main__":
    main()
