#!/usr/bin/env python3
"""Render a 24.0s 9:16 vertical (1080x1920 @ 60fps) Chinese promo video for Xiaohongshu.

Features:
  - Frame 0 is a complete, thumb-stopping Chinese cover poster (zero blank frames)
  - All UI stays inside Xiaohongshu safe zones (top >= 180px, bottom <= 1620px, right margin clear)
  - Real PhraseSans.woff2 rendered live in headless Google Chrome (authentic OpenType calt/ss01/ss02)
  - 48kHz stereo studio sound design (warm Rhodes chords, crisp keyclicks, click pops, chimes)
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
OUT = ROOT / "docs/assets/phrase-sans-xhs-zh.mp4"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

WIDTH = 1080
HEIGHT = 1920
FPS = 60
DURATION = 24.0
SR = 48000

DEW_BODY = "M560 87C590 84 606 108 620 141C660 235 740 345 800 450C835 520 848 590 846 650C846 830 720 944 520 944C330 944 195 840 192 660C186 540 260 410 360 270C430 172 500 100 560 87Z"
DEW_BAND = "M170 715C300 835 420 852 520 852C650 852 770 800 870 672V960H170Z"


def synthesize_audio(out_wav: Path) -> None:
    """Synthesize clean 48kHz stereo tactile sound design synced to every Chinese scene."""
    n_samples = int(DURATION * SR)
    audio = np.zeros((n_samples, 2), dtype=np.float64)
    rng = np.random.default_rng(77)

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
        snap = (rng.standard_normal(len(t)) * 0.42) * np.exp(-t / 0.0035)
        snap = np.convolve(snap, [0.25, 0.5, 0.25], mode="same")
        ping = np.sin(2 * math.pi * 1850 * pitch_mul * t) * np.exp(-t / 0.004) * 0.34
        return body * 0.55 + snap * 0.65 + ping

    def mouse_click():
        dur = 0.035
        t = np.arange(int(dur * SR)) / SR
        return (
            np.sin(2 * math.pi * 950 * t) * np.exp(-t / 0.0025) * 0.5
            + np.sin(2 * math.pi * 2400 * t) * np.exp(-t / 0.0018) * 0.35
            + rng.standard_normal(len(t)) * np.exp(-t / 0.002) * 0.28
        )

    def whoosh(dur: float = 0.24):
        n = int(dur * SR)
        t = np.arange(n) / SR
        env = np.sin(math.pi * (t / dur)) ** 2
        freq = 110.0 + 190.0 * (t / dur)
        phase = 2 * math.pi * np.cumsum(freq) / SR
        return np.sin(phase) * env * 0.28 + np.sin(phase * 3.0) * env * 0.06

    # Warm chord progression
    chords = [
        (0.0, 3.8, [261.63, 329.63, 392.00, 493.88]),
        (3.8, 6.2, [220.00, 261.63, 329.63, 392.00, 493.88]),
        (6.2, 12.8, [174.61, 261.63, 329.63, 392.00]),
        (12.8, 16.2, [196.00, 293.66, 329.63, 392.00]),
        (16.2, 20.6, [220.00, 329.63, 392.00, 493.88]),
        (20.6, 24.0, [130.81, 261.63, 329.63, 392.00, 587.33]),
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

    # Beat 1: Opening triad + category pill chimes
    for dt, f, p in [(0.12, 523.25, -0.25), (0.34, 659.25, 0.0), (0.56, 783.99, 0.25)]:
        add_mono(dt, soft_tone(f, 0.55, attack=0.006), pan=p, gain=0.15)
    for dt, f, p in [(1.30, 587.33, -0.25), (1.48, 783.99, 0.0), (1.66, 987.77, 0.25)]:
        add_mono(dt, soft_tone(f, 0.45, attack=0.006), pan=p, gain=0.13)

    # Transitions
    for ct in (3.72, 6.12, 12.72, 16.12, 20.52):
        add_mono(ct, whoosh(0.24), pan=0.0, gain=0.24)
    for dt, f in [(3.82, 523.25), (3.88, 659.25), (3.94, 783.99), (4.00, 987.77)]:
        add_mono(dt, soft_tone(f, 0.9, attack=0.01), pan=0.0, gain=0.13)

    # Beat 3: Dropdown open + Phrase Sans select + Solid + Highlight clicks
    add_mono(7.45, mouse_click(), pan=-0.2, gain=0.36)
    add_mono(9.05, mouse_click(), pan=-0.1, gain=0.40)
    for dt, f, p in [(9.09, 587.33, -0.3), (9.17, 783.99, 0.0), (9.25, 1046.5, 0.3)]:
        add_mono(dt, soft_tone(f, 0.65, attack=0.005), pan=p, gain=0.16)
    add_mono(10.50, mouse_click(), pan=0.1, gain=0.30)
    add_mono(10.53, soft_tone(659.25, 0.32, attack=0.005), pan=0.1, gain=0.13)
    add_mono(11.50, mouse_click(), pan=0.2, gain=0.30)
    add_mono(11.53, soft_tone(880.0, 0.42, attack=0.005), pan=0.2, gain=0.15)

    # Beat 4: 3 vertical spec cards pop in
    for st, f, p in [(13.10, 523.25, -0.25), (13.45, 659.25, 0.0), (13.80, 783.99, 0.25)]:
        add_mono(st, soft_tone(f, 0.50, attack=0.005), pan=p, gain=0.15)

    # Beat 5: Typing "stairs." + ascending stair sparkle
    add_mono(16.35, soft_tone(587.33, 0.45, attack=0.006), pan=0.0, gain=0.12)
    for i in range(7):
        add_mono(17.62 + i * 0.115, keyclick(0.95 + i * 0.04), pan=-0.1 + i * 0.03, gain=0.34)
    for i, f in enumerate([523.25, 659.25, 783.99, 1046.5, 1318.5]):
        add_mono(17.72 + i * 0.085, soft_tone(f, 0.55, attack=0.006), pan=-0.25 + i * 0.12, gain=0.12)

    # Beat 6: Closing card warm resolve
    for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
        add_mono(20.72 + i * 0.06, soft_tone(f, 1.5, attack=0.012), pan=-0.15 + i * 0.1, gain=0.13)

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
<html lang="zh-Hans">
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
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #f7f5ef;
  color: #14171f;
  font-family: "PingFang SC", "Hiragino Sans GB", "HankenVar", -apple-system, sans-serif;
  -webkit-font-smoothing: antialiased;
}}
.scene {{
  position: absolute;
  inset: 0;
  display: none;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  padding: 210px 64px 310px;
}}
.scene.active {{ display: flex; }}
canvas.bg-canvas {{
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  pointer-events: none;
}}

/* --- Scene 1: Thumb-stopping Chinese Cover Poster --- */
#s1 {{
  background: #f7f5ef;
  gap: 44px;
}}
.s1-kicker {{
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 13px 28px;
  border-radius: 999px;
  background: #ffffff;
  border: 2px solid #e4e0d5;
  font-size: 28px;
  font-weight: 600;
  color: #4b5263;
  box-shadow: 0 6px 20px rgba(17, 19, 24, 0.05);
}}
.s1-headline {{
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}}
.s1-line {{
  font-size: 96px;
  font-weight: 800;
  letter-spacing: -0.02em;
  line-height: 1.18;
  color: #111318;
}}
.s1-accent-wrap {{
  position: relative;
  display: inline-block;
}}
.s1-wave {{
  position: absolute;
  left: 0;
  bottom: -24px;
  overflow: visible;
}}
.s1-preview-card {{
  margin-top: 26px;
  width: 920px;
  background: #ffffff;
  border-radius: 34px;
  border: 2px solid #e6e3da;
  box-shadow: 0 24px 64px rgba(15, 23, 42, 0.08);
  padding: 48px 54px;
  text-align: left;
}}
.s1-card-label {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 26px;
  font-size: 24px;
  font-weight: 600;
  color: #848b99;
}}
.s1-card-sample {{
  font-family: "Phrase Sans", sans-serif;
  font-feature-settings: "calt" 1;
  font-kerning: normal;
  font-size: 56px;
  line-height: 1.65;
  color: #14171f;
}}
.s1-pills {{
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 18px;
  flex-wrap: wrap;
}}
.s1-pill {{
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 15px 28px;
  border-radius: 999px;
  background: #ffffff;
  border: 2px solid #e4e0d5;
  font-size: 29px;
  font-weight: 700;
  color: #262b36;
  box-shadow: 0 6px 18px rgba(17, 19, 24, 0.04);
}}
.s1-pill i {{
  width: 15px;
  height: 15px;
  border-radius: 50%;
  display: inline-block;
}}

/* --- Scene 2: Brand Reveal --- */
#s2 {{
  background: #1b84f6;
}}
.s2-center {{
  position: relative;
  z-index: 2;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 28px;
}}
.s2-title {{
  font-family: "HankenVar", sans-serif;
  font-size: 152px;
  font-weight: 800;
  letter-spacing: -0.045em;
  color: #0b1224;
  line-height: 1;
}}
.s2-sub {{
  font-size: 52px;
  font-weight: 700;
  color: rgba(11, 18, 36, 0.90);
}}
.s2-tag {{
  margin-top: 8px;
  padding: 14px 32px;
  border-radius: 999px;
  background: rgba(11, 18, 36, 0.14);
  font-size: 30px;
  font-weight: 600;
  color: #0b1224;
}}

/* --- Scene 3: Vertical Editor Font Switcher --- */
#s3 {{
  background: radial-gradient(ellipse at center, #1d2433 0%, #0b0e15 70%, #05070b 100%);
  gap: 36px;
}}
.s3-step {{
  font-size: 36px;
  font-weight: 700;
  color: #e8eef8;
  letter-spacing: 0.01em;
  text-align: center;
}}
.doc-card {{
  position: relative;
  width: 940px;
  height: 920px;
  border-radius: 36px;
  background: #ffffff;
  box-shadow: 0 36px 110px rgba(0, 0, 0, 0.6);
  padding: 54px 60px;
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
  gap: 16px;
  padding: 18px 26px;
  border-radius: 16px;
  background: #f2f4f8;
  border: 2px solid #dfe3ec;
  font-family: "HankenVar", sans-serif;
  font-size: 32px;
  font-weight: 700;
  color: #14171f;
  min-width: 310px;
}}
.font-pill .aa {{ color: #8b92a1; font-weight: 500; }}
.font-pill .chev {{ margin-left: auto; color: #6b7280; font-size: 24px; }}
.dropdown {{
  position: absolute;
  top: 84px;
  left: 0;
  width: 330px;
  background: #ffffff;
  border-radius: 20px;
  border: 2px solid #dfe3ec;
  box-shadow: 0 24px 64px rgba(15, 23, 42, 0.22);
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  z-index: 10;
  opacity: 0;
  transform-origin: top left;
}}
.dd-item {{
  padding: 16px 20px;
  border-radius: 12px;
  font-family: "HankenVar", sans-serif;
  font-size: 30px;
  font-weight: 600;
  color: #1f2430;
}}
.dd-item.hovered {{
  background: #1b84f6;
  color: #ffffff;
}}
.s3-state-badge {{
  font-size: 24px;
  font-weight: 600;
  color: #6b7280;
  background: #f5f6fa;
  border: 1.5px solid #e4e7ef;
  padding: 10px 18px;
  border-radius: 999px;
}}
.doc-body {{
  margin: auto 0;
  font-size: 62px;
  line-height: 1.68;
  letter-spacing: -0.015em;
  color: #14171f;
  white-space: pre-line;
}}
.doc-body.arial {{ font-family: Arial, Helvetica, sans-serif; }}
.doc-body.phrasesans {{ font-family: "Phrase Sans", sans-serif; font-kerning: normal; }}
.sel-bg {{
  background: rgba(164, 206, 255, 0.72);
  border-radius: 8px;
  padding: 2px 6px;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}}
.doc-bottom {{
  display: flex;
  flex-direction: column;
  gap: 24px;
  border-top: 2px solid #edf0f5;
  padding-top: 28px;
}}
.mini-legend {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 26px;
  font-weight: 600;
  color: #525866;
}}
.mini-legend span {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
}}
.mini-legend i {{
  width: 14px;
  height: 14px;
  border-radius: 50%;
  display: inline-block;
}}
.mode-pills {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  background: #f2f4f8;
  padding: 8px;
  border-radius: 999px;
}}
.mode-pill {{
  text-align: center;
  padding: 15px 12px;
  border-radius: 999px;
  font-size: 27px;
  font-weight: 700;
  color: #525866;
}}
.mode-pill.active {{
  background: #14171f;
  color: #ffffff;
}}
.s3-foot {{
  font-size: 28px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.68);
  text-align: center;
}}
#cursor {{
  position: absolute;
  z-index: 50;
  width: 54px;
  height: 54px;
  pointer-events: none;
  filter: drop-shadow(0 8px 14px rgba(0, 0, 0, 0.35));
}}

/* --- Scene 4: 3 Stacked Spec Cards (Cream) --- */
#s4 {{
  background: #f7f5ef;
  gap: 44px;
}}
.s4-heading {{
  font-size: 74px;
  font-weight: 800;
  color: #111318;
  text-align: center;
}}
.s4-stack {{
  width: 920px;
  display: flex;
  flex-direction: column;
  gap: 28px;
}}
.s4-card {{
  background: #ffffff;
  border: 2px solid #e6e2d8;
  border-radius: 32px;
  padding: 40px 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
  box-shadow: 0 14px 40px rgba(15, 23, 42, 0.05);
}}
.s4-num {{
  font-family: "HankenVar", sans-serif;
  font-size: 102px;
  font-weight: 800;
  letter-spacing: -0.045em;
  line-height: 1;
  flex-shrink: 0;
}}
.s4-meta {{
  text-align: right;
}}
.s4-title {{
  font-size: 38px;
  font-weight: 700;
  color: #14171f;
  margin-bottom: 8px;
}}
.s4-desc {{
  font-size: 25px;
  font-weight: 500;
  color: #6b7280;
}}
.s4-foot {{
  font-size: 28px;
  font-weight: 600;
  color: #6b7280;
}}

/* --- Scene 5: Word Boundary Punchline + Rising Stairs --- */
#s5 {{
  background: #f7f5ef;
  gap: 38px;
}}
.s5-badge {{
  position: relative;
  z-index: 3;
  padding: 14px 30px;
  border-radius: 999px;
  background: #ffffff;
  border: 2px solid #e4e0d5;
  font-size: 30px;
  font-weight: 700;
  color: #4b5263;
}}
.s5-card {{
  position: relative;
  z-index: 3;
  width: 940px;
  background: #ffffff;
  border: 2px solid #e6e2d8;
  border-radius: 36px;
  padding: 72px 44px;
  text-align: center;
  box-shadow: 0 20px 56px rgba(15, 23, 42, 0.07);
}}
.s5-text {{
  font-family: "Phrase Sans", sans-serif;
  font-kerning: normal;
  font-feature-settings: "calt" 1;
  font-size: 74px;
  letter-spacing: -0.02em;
  color: #111318;
  white-space: pre;
}}
.s5-caret {{
  display: inline-block;
  width: 4.5px;
  height: 1.04em;
  background: #1b84f6;
  vertical-align: -0.15em;
  margin-left: 3px;
  border-radius: 3px;
}}
.s5-explain {{
  position: relative;
  z-index: 3;
  font-size: 38px;
  font-weight: 700;
  color: #14171f;
  text-align: center;
  opacity: 0;
}}
.s5-explain span {{
  color: #1b84f6;
}}

/* --- Scene 6: Dark Closing CTA --- */
#s6 {{
  background: #0a0c12;
}}
.s6-center {{
  position: relative;
  z-index: 3;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 30px;
  text-align: center;
}}
.s6-brand {{
  display: inline-flex;
  align-items: center;
  gap: 16px;
  padding: 12px 28px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.09);
  border: 1.5px solid rgba(255, 255, 255, 0.16);
  color: #e2eaf8;
  font-family: "NunitoVar", sans-serif;
  font-size: 34px;
  font-weight: 800;
}}
.s6-title {{
  font-family: "HankenVar", sans-serif;
  font-size: 146px;
  font-weight: 800;
  letter-spacing: -0.045em;
  color: #ffffff;
  line-height: 1;
}}
.s6-sub {{
  font-size: 42px;
  font-weight: 700;
  color: #c8d3e6;
}}
.s6-url-pill {{
  margin-top: 10px;
  padding: 22px 46px;
  border-radius: 999px;
  background: #1b84f6;
  color: #ffffff;
  font-family: "HankenVar", sans-serif;
  font-size: 44px;
  font-weight: 800;
  letter-spacing: -0.015em;
  box-shadow: 0 18px 46px rgba(27, 132, 246, 0.4);
}}
.s6-repo {{
  font-size: 28px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.56);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}}
</style>
</head>
<body>

<!-- SCENE 1: Chinese Cover Poster (100% crisp at Frame 0!) -->
<section class="scene active" id="s1">
  <div class="s1-kicker">✨ 免费开源字体 · 不用装插件</div>
  <div class="s1-headline">
    <div class="s1-line">一款能自动标注</div>
    <div class="s1-line">
      <span class="s1-accent-wrap" id="s1Accent">英语短语的字体<svg class="s1-wave" id="s1Wave" width="660" height="40" viewBox="0 0 660 40" fill="none">
          <path id="swB" stroke="#1b84f6" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
          <path id="swP" stroke="#9333ea" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
          <path id="swA" stroke="#e58600" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
        </svg></span>
    </div>
  </div>

  <div class="s1-preview-card">
    <div class="s1-card-label">
      <span>Phrase Sans · 实时三色标注</span>
      <span style="font-family:ui-monospace,monospace;font-size:21px">Zero JS</span>
    </div>
    <div class="s1-card-sample">On my own, I broke the ice<br>and figured it out.</div>
  </div>

  <div class="s1-pills">
    <span class="s1-pill" id="hp1"><i style="background:#1b84f6"></i>短语动词</span>
    <span class="s1-pill" id="hp2"><i style="background:#9333ea"></i>地道习语</span>
    <span class="s1-pill" id="hp3"><i style="background:#e58600"></i>高频表达</span>
  </div>
</section>

<!-- SCENE 2: Brand Reveal -->
<section class="scene" id="s2">
  <canvas class="bg-canvas" id="c2" width="1080" height="1920"></canvas>
  <div class="s2-center" id="s2Content">
    <div class="s2-title">Phrase Sans</div>
    <div class="s2-sub" id="s2Sub">换个字体，英语短语自动高亮</div>
    <div class="s2-tag" id="s2Tag">无需插件 · 无需代码 · 打字即显</div>
  </div>
</section>

<!-- SCENE 3: Vertical Font Switcher Mockup -->
<section class="scene" id="s3">
  <div class="s3-step" id="s3Step">① 选中英文 → ② 切换为 Phrase Sans</div>
  <div class="doc-card" id="docCard">
    <div class="doc-top">
      <div class="font-select-wrap">
        <div class="font-pill">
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
      <div class="s3-state-badge" id="s3Badge">普通字体</div>
    </div>

    <div class="doc-body arial" id="docBody"><span class="sel-bg" id="docSel">On my own, I broke the ice
and figured it out
right away.</span></div>

    <div class="doc-bottom">
      <div class="mini-legend">
        <span><i style="background:#1b84f6"></i>短语动词</span>
        <span><i style="background:#9333ea"></i>地道习语</span>
        <span><i style="background:#e58600"></i>高频表达</span>
      </div>
      <div class="mode-pills">
        <div class="mode-pill active" id="mpWave">波浪线</div>
        <div class="mode-pill" id="mpSolid">实线</div>
        <div class="mode-pill" id="mpHl">荧光笔</div>
      </div>
    </div>

    <svg id="cursor" viewBox="0 0 32 32" fill="none">
      <path d="M5 3L26 16.5L16.2 18.6L21.5 28L17.4 30.2L12.1 20.8L6 27V3Z" fill="#111318" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/>
    </svg>
  </div>
  <div class="s3-foot">支持 Word · Pages · Obsidian · Notion · 浏览器</div>
</section>

<!-- SCENE 4: 3 Stacked Big-Number Spec Cards -->
<section class="scene" id="s4">
  <div class="s4-heading" id="s4Head">全部写进字体文件里</div>
  <div class="s4-stack">
    <div class="s4-card" id="stat1">
      <div class="s4-num" style="color:#1b84f6" id="num1">8,811</div>
      <div class="s4-meta">
        <div class="s4-title">高频英语短语</div>
        <div class="s4-desc">精选自真实油管英语视频语料</div>
      </div>
    </div>
    <div class="s4-card" id="stat2">
      <div class="s4-num" style="color:#9333ea" id="num2">116K+</div>
      <div class="s4-meta">
        <div class="s4-title">变形与可分离写法</div>
        <div class="s4-desc">过去式 · 进行时 · 人称与代词自动识别</div>
      </div>
    </div>
    <div class="s4-card" id="stat3">
      <div class="s4-num" style="color:#e58600">0 JS</div>
      <div class="s4-meta">
        <div class="s4-title">纯 OpenType 驱动</div>
        <div class="s4-desc">网页字体仅 726 KB · 零排版抖动</div>
      </div>
    </div>
  </div>
  <div class="s4-foot" id="s4Foot">浅色 / 深色模式通用 · 可单独隐藏任意分类</div>
</section>

<!-- SCENE 5: Live Word-Boundary Magic -->
<section class="scene" id="s5">
  <canvas class="bg-canvas" id="c5" width="1080" height="1920"></canvas>
  <div class="s5-badge">严格识别词边界 · 绝不乱划</div>
  <div class="s5-card">
    <div class="s5-text" id="s5Text"></div>
  </div>
  <div class="s5-explain" id="s5Explain"><span>up</span> 变成 <span>upstairs</span>，下划线瞬间消失</div>
</section>

<!-- SCENE 6: Dark Closing CTA -->
<section class="scene" id="s6">
  <canvas class="bg-canvas" id="c6" width="1080" height="1920"></canvas>
  <div class="s6-center" id="s6Content">
    <div class="s6-brand">
      <svg width="38" height="38" viewBox="70 66 900 900">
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
    <div class="s6-sub">免费下载 · 网页直接试玩</div>
    <div class="s6-url-pill">lingodew.com/phrase-sans</div>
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

function buildWavePath(x0, x1, yMid, amp, phase) {{
  const samples = 44;
  const freq = (Math.PI * 2) / 48;
  let d = "";
  for (let i = 0; i <= samples; i++) {{
    const x = x0 + ((x1 - x0) * i) / samples;
    const y = yMid + Math.sin(x * freq + phase) * amp;
    d += (i === 0 ? "M " : " L ") + x.toFixed(1) + " " + y.toFixed(1);
  }}
  return d;
}}

const s1Wave = document.getElementById("s1Wave");
const swB = document.getElementById("swB");
const swP = document.getElementById("swP");
const swA = document.getElementById("swA");
const s1Accent = document.getElementById("s1Accent");
let waveSeg = 220;

window.__initWave = () => {{
  const rawW = Math.round(s1Accent.getBoundingClientRect().width) || 660;
  waveSeg = rawW / 3;
  s1Wave.setAttribute("width", String(rawW));
  s1Wave.setAttribute("viewBox", `0 0 ${{rawW}} 40`);
  window.__drawHookWave(0);
}};
window.__drawHookWave = (phase) => {{
  swB.setAttribute("d", buildWavePath(0, waveSeg, 20, 8, phase));
  swP.setAttribute("d", buildWavePath(waveSeg, waveSeg * 2, 20, 8, phase));
  swA.setAttribute("d", buildWavePath(waveSeg * 2, waveSeg * 3, 20, 8, phase));
}};
window.__initWave();

function drawContours(canvasId, t, colors) {{
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 1080, 1920);
  const lines = 24;
  for (let edge = 0; edge < 2; edge++) {{
    const isTop = edge === 0;
    for (let i = 0; i < lines; i++) {{
      const frac = i / lines;
      ctx.beginPath();
      const baseY = isTop ? -30 + i * 20 : 1950 - i * 20;
      for (let x = -20; x <= 1100; x += 20) {{
        const phase = x * 0.0042 + t * (isTop ? 1.15 : -1.05) + i * 0.09;
        const wave =
          Math.sin(phase) * (66 + i * 2.5) +
          Math.cos(x * 0.007 - t * 0.8 + i * 0.12) * 28;
        const y = baseY + wave;
        if (x === -20) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      ctx.strokeStyle = colors[i % colors.length];
      ctx.globalAlpha = 0.25 + (1 - frac) * 0.6;
      ctx.lineWidth = 2.6;
      ctx.stroke();
    }}
  }}
  ctx.globalAlpha = 1;
}}

const particles = Array.from({{ length: 160 }}, (_, i) => {{
  const s = (k) => {{
    const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453;
    return v - Math.floor(v);
  }};
  const colors = ["#1b84f6", "#9333ea", "#e58600", "#38bdf8", "#c084fc"];
  return {{
    x: s(1) * 1080,
    delay: s(2) * 0.45,
    speed: 190 + s(3) * 320,
    drift: (s(4) - 0.5) * 80,
    r: 3.0 + s(5) * 6.0,
    color: colors[i % colors.length],
    alpha: 0.38 + s(6) * 0.52,
  }};
}});

function drawStairsScene(dt) {{
  const canvas = document.getElementById("c5");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 1080, 1920);
  if (dt <= 0) return;

  const layers = [
    {{ color: "rgba(27, 132, 246, 0.13)", steps: 7, maxH: 390, delay: 0.0, offsetX: -20 }},
    {{ color: "rgba(147, 51, 234, 0.14)", steps: 6, maxH: 325, delay: 0.12, offsetX: 80 }},
    {{ color: "rgba(229, 134, 0, 0.16)", steps: 5, maxH: 255, delay: 0.22, offsetX: 200 }},
  ];
  for (const L of layers) {{
    const p = easeOut((dt - L.delay) / 0.85);
    if (p <= 0) continue;
    ctx.beginPath();
    ctx.moveTo(0, 1920);
    const stepW = (1080 - L.offsetX) / L.steps;
    let curY = 1920;
    for (let s = 0; s < L.steps; s++) {{
      const sx = L.offsetX + s * stepW;
      const targetH = ((s + 1) / L.steps) * L.maxH * p;
      const sy = 1920 - targetH;
      ctx.lineTo(Math.max(0, sx), curY);
      ctx.lineTo(Math.max(0, sx), sy);
      ctx.lineTo(sx + stepW, sy);
      curY = sy;
    }}
    ctx.lineTo(1080, 1920);
    ctx.closePath();
    ctx.fillStyle = L.color;
    ctx.fill();
  }}

  for (const pt of particles) {{
    const age = dt - pt.delay;
    if (age <= 0) continue;
    const y = 1890 - age * pt.speed * 0.8;
    const x = pt.x + Math.sin(age * 3.0 + pt.x) * 18 + pt.drift * age * 0.35;
    const fade = Math.max(0, Math.min(1, age * 4)) * Math.max(0, 1 - Math.max(0, (1750 - y) / 720));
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

const hp1 = document.getElementById("hp1");
const hp2 = document.getElementById("hp2");
const hp3 = document.getElementById("hp3");
const s2Content = document.getElementById("s2Content");
const s2Sub = document.getElementById("s2Sub");
const s2Tag = document.getElementById("s2Tag");
const s3Step = document.getElementById("s3Step");
const fontLabel = document.getElementById("fontLabel");
const dropdown = document.getElementById("dropdown");
const ddArial = document.getElementById("ddArial");
const ddPhrase = document.getElementById("ddPhrase");
const docBody = document.getElementById("docBody");
const docSel = document.getElementById("docSel");
const cursor = document.getElementById("cursor");
const s3Badge = document.getElementById("s3Badge");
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
const s5Explain = document.getElementById("s5Explain");
const s6Content = document.getElementById("s6Content");

window.__setTime = (t) => {{
  // === SCENE 1: 0.0 -> 3.8s ===
  if (t < 3.8) {{
    showScene(0);
    window.__drawHookWave(-t * 5.2);
    for (const [el, dtPill] of [[hp1, t - 1.25], [hp2, t - 1.43], [hp3, t - 1.61]]) {{
      const lift = dtPill > 0 ? Math.sin(Math.min(1, dtPill / 0.45) * Math.PI) * -10 : 0;
      el.style.transform = `translateY(${{lift.toFixed(2)}}px)`;
    }}
    return;
  }}

  // === SCENE 2: 3.8 -> 6.2s ===
  if (t < 6.2) {{
    showScene(1);
    const dt = t - 3.8;
    drawContours("c2", dt, ["#0a132a", "#0d1b3d", "#071024"]);
    const pt = easeOut(dt / 0.4);
    const ps = easeOut((dt - 0.35) / 0.42);
    const pg = easeOut((dt - 0.65) / 0.42);
    s2Content.style.opacity = pt;
    s2Content.style.transform = `scale(${{0.93 + 0.07 * pt}})`;
    s2Sub.style.opacity = ps;
    s2Tag.style.opacity = pg;
    return;
  }}

  // === SCENE 3: 6.2 -> 12.8s ===
  if (t < 12.8) {{
    showScene(2);
    const dt = t - 6.2;
    const isSelected = dt < 2.85;
    const ddOpen = dt >= 1.25 && dt < 2.85;
    const hoverPhrase = dt >= 1.95 && dt < 2.85;

    // Cursor inside .doc-card (940x920)
    let cx = 420, cy = 420;
    if (dt < 1.25) {{
      const p = easeInOut((dt - 0.25) / 0.92);
      cx = lerp(420, 220, p);
      cy = lerp(420, 88, p);
    }} else if (dt < 2.85) {{
      const p = easeInOut((dt - 1.40) / 0.65);
      cx = lerp(220, 210, p);
      cy = lerp(88, 226, p);
    }} else if (dt < 4.30) {{
      const p = easeInOut((dt - 3.40) / 0.80);
      cx = lerp(210, 470, p);
      cy = lerp(226, 822, p);
    }} else if (dt < 5.30) {{
      const p = easeInOut((dt - 4.55) / 0.65);
      cx = lerp(470, 745, p);
      cy = lerp(822, 822, p);
    }} else {{
      cx = 745;
      cy = 822;
    }}
    cursor.style.left = `${{cx}}px`;
    cursor.style.top = `${{cy}}px`;

    const ddProg = ddOpen ? easeOut((dt - 1.25) / 0.16) : 0;
    dropdown.style.opacity = ddProg;
    dropdown.style.transform = `translateY(${{(1 - ddProg) * -10}}px) scale(${{0.97 + 0.03 * ddProg}})`;
    ddArial.classList.toggle("hovered", ddOpen && !hoverPhrase);
    ddPhrase.classList.toggle("hovered", hoverPhrase);

    if (isSelected) {{
      s3Step.textContent = "① 选中英文 → ② 切换为 Phrase Sans";
      fontLabel.textContent = "Arial";
      docBody.className = "doc-body arial";
      docBody.style.fontFeatureSettings = '"calt" 0';
      docSel.className = "sel-bg";
      s3Badge.textContent = "普通字体";
      mpWave.className = "mode-pill active";
      mpSolid.className = "mode-pill";
      mpHl.className = "mode-pill";
    }} else {{
      fontLabel.textContent = "Phrase Sans";
      docBody.className = "doc-body phrasesans";
      docSel.className = "";
      if (dt >= 5.30) {{
        s3Step.textContent = "一键切换 3 种标注样式 · 零排版抖动";
        docBody.style.fontFeatureSettings = '"calt" 1, "ss02" 1';
        s3Badge.textContent = "荧光笔模式";
        mpWave.className = "mode-pill";
        mpSolid.className = "mode-pill";
        mpHl.className = "mode-pill active";
      }} else if (dt >= 4.30) {{
        s3Step.textContent = "一键切换 3 种标注样式 · 零排版抖动";
        docBody.style.fontFeatureSettings = '"calt" 1, "ss01" 1';
        s3Badge.textContent = "实线模式";
        mpWave.className = "mode-pill";
        mpSolid.className = "mode-pill active";
        mpHl.className = "mode-pill";
      }} else {{
        s3Step.textContent = "三色短语瞬间自动亮起 ✨";
        docBody.style.fontFeatureSettings = '"calt" 1';
        s3Badge.textContent = "波浪线模式";
        mpWave.className = "mode-pill active";
        mpSolid.className = "mode-pill";
        mpHl.className = "mode-pill";
      }}
    }}
    return;
  }}

  // === SCENE 4: 12.8 -> 16.2s ===
  if (t < 16.2) {{
    showScene(3);
    const dt = t - 12.8;
    const ph = easeOut(dt / 0.35);
    s4Head.style.opacity = ph;
    s4Head.style.transform = `translateY(${{(1 - ph) * 20}}px)`;

    const p1 = easeOut((dt - 0.22) / 0.55);
    const p2 = easeOut((dt - 0.55) / 0.55);
    const p3 = easeOut((dt - 0.88) / 0.55);
    const pf = easeOut((dt - 1.25) / 0.45);

    for (const [el, p] of [[stat1, p1], [stat2, p2], [stat3, p3]]) {{
      el.style.opacity = p;
      el.style.transform = `translateY(${{(1 - p) * 32}}px)`;
    }}
    num1.textContent = Math.round(8811 * p1).toLocaleString("en-US");
    num2.textContent = `${{Math.round(116 * p2)}}K+`;
    s4Foot.style.opacity = pf;
    return;
  }}

  // === SCENE 5: 16.2 -> 20.6s ===
  if (t < 20.6) {{
    showScene(4);
    const dt = t - 16.2;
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
    s5Explain.style.opacity = easeOut((dt - 1.85) / 0.42);
    drawStairsScene(stairAge);
    return;
  }}

  // === SCENE 6: 20.6 -> 24.0s ===
  showScene(5);
  const dt = t - 20.6;
  drawContours("c6", dt, ["#1b84f6", "#9333ea", "#e58600"]);
  const p = easeOut(dt / 0.45);
  s6Content.style.opacity = p;
  s6Content.style.transform = `scale(${{0.94 + 0.06 * p}})`;
}};
</script>
</body>
</html>"""


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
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
        wav_path = Path(tmp) / "audio.wav"
        synthesize_audio(wav_path)
        print(f"Synthesized 48kHz stereo audio ({wav_path.stat().st_size / 1024:.1f} KiB)")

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
            str(OUT),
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

    print(
        f"Saved Xiaohongshu Chinese promo video: {OUT} "
        f"({OUT.stat().st_size / 1024 / 1024:.2f} MiB, {DURATION}s @ {FPS}fps 1080x1920)"
    )


if __name__ == "__main__":
    main()
