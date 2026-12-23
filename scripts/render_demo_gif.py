#!/usr/bin/env python3
"""Render docs/assets/demo.gif (960x320, 15fps) using real PhraseSans.woff2 in Chrome."""

from __future__ import annotations

import base64
import subprocess
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/assets/demo.gif"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

WIDTH = 960
HEIGHT = 320
FPS = 15
DURATION = 8.4  # seconds (126 frames)

HTML_TEMPLATE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
@font-face {{
  font-family: "Phrase Sans";
  src: url("data:font/woff2;base64,{woff2_b64}") format("woff2");
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  width: {w}px;
  height: {h}px;
  overflow: hidden;
  background: #f8f5ee;
  color: #16181d;
  position: relative;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}}
.stage {{
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 0 56px;
}}
.line-wrap {{
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 92px;
  width: 100%;
}}
.text {{
  font-family: "Phrase Sans", sans-serif;
  font-kerning: normal;
  font-feature-settings: "calt" 1;
  font-size: 62px;
  line-height: 1.32;
  letter-spacing: -0.015em;
  text-align: center;
  white-space: pre;
}}
.text.medium {{
  font-size: 40px;
  white-space: normal;
  max-width: 840px;
}}
.caret {{
  display: inline-block;
  width: 3.5px;
  height: 1.05em;
  background: #1b84f6;
  vertical-align: -0.16em;
  margin-left: 2px;
  border-radius: 2px;
}}
.ghost {{
  position: absolute;
  top: 22px;
  font-family: "Phrase Sans", sans-serif;
  font-feature-settings: "calt" 1;
  font-size: 36px;
  opacity: 0;
  color: #8c897f;
}}
.pill-bar {{
  position: absolute;
  bottom: 22px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 10px;
  opacity: 0;
}}
.pill {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
  color: #525866;
  background: rgba(255, 255, 255, 0.85);
  border: 1px solid #e3dfd4;
}}
.pill.active {{
  background: #16181d;
  color: #ffffff;
  border-color: #16181d;
}}
.dot {{
  width: 8px;
  height: 8px;
  border-radius: 50%;
}}
.badge-corner {{
  position: absolute;
  top: 18px;
  right: 22px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: #6b685f;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid #e3dfd4;
  padding: 4px 10px;
  border-radius: 999px;
}}
</style>
</head>
<body>
  <div class="badge-corner" id="badge">font-feature-settings: "calt" 1</div>
  <div class="stage">
    <div class="ghost" id="ghost">She picked it up</div>
    <div class="line-wrap" id="wrap">
      <div class="text" id="main"></div>
    </div>
  </div>
  <div class="pill-bar" id="pills">
    <span class="pill"><i class="dot" style="background:#1b84f6"></i>Phrasal Verb</span>
    <span class="pill"><i class="dot" style="background:#9333ea"></i>Idiom</span>
    <span class="pill"><i class="dot" style="background:#e58600"></i>Expression</span>
    <span class="pill" id="modePill">Wavy</span>
  </div>

<script>
const main = document.getElementById("main");
const ghost = document.getElementById("ghost");
const pills = document.getElementById("pills");
const modePill = document.getElementById("modePill");
const badge = document.getElementById("badge");

const S1_BASE = "She picked it up";
const S1_EXT = "stairs.";
const S2 = "On my own, I broke the ice\\nand figured it out.";

function setText(el, str, showCaret) {{
  el.textContent = str;
  if (showCaret) {{
    const c = document.createElement("span");
    c.className = "caret";
    el.appendChild(c);
  }}
}}

window.__setTime = (t) => {{
  const blink = Math.floor(t * 2.2) % 2 === 0;
  // Beat 1: 0.0 -> 1.4s type "She picked it up", hold -> 2.3s
  if (t < 2.3) {{
    const n = Math.min(S1_BASE.length, Math.floor((t / 1.35) * S1_BASE.length) + 1);
    main.className = "text";
    main.style.fontFeatureSettings = '"calt" 1';
    main.style.opacity = "1";
    main.style.transform = "translateY(0)";
    ghost.style.opacity = "0";
    pills.style.opacity = "0";
    badge.textContent = 'font-feature-settings: "calt" 1';
    setText(main, S1_BASE.slice(0, n), n < S1_BASE.length || blink);
    return;
  }}

  // Beat 2: 2.3 -> 3.0s type "stairs.", hold -> 4.1s (underline vanishes!)
  if (t < 4.1) {{
    const p = Math.min(1, (t - 2.3) / 0.65);
    const k = Math.min(S1_EXT.length, Math.floor(p * S1_EXT.length) + 1);
    const fadeOut = t > 3.75 ? Math.max(0, 1 - (t - 3.75) / 0.35) : 1;
    main.className = "text";
    main.style.fontFeatureSettings = '"calt" 1';
    main.style.opacity = String(fadeOut);
    main.style.transform = `translateY(${{(1 - fadeOut) * -14}}px)`;
    // Show subtle ghost of previous matched phrase above
    const gIn = Math.min(1, (t - 2.35) / 0.3);
    ghost.style.opacity = String(0.55 * gIn * fadeOut);
    pills.style.opacity = "0";
    badge.textContent = 'word boundary clears underline';
    setText(main, S1_BASE + S1_EXT.slice(0, k), k < S1_EXT.length || blink);
    return;
  }}

  // Beat 3: 4.1 -> 8.4s type 3-color sentence + cycle Wavy -> Solid -> Highlight
  const dt = t - 4.1;
  ghost.style.opacity = "0";
  main.className = "text medium";
  main.style.opacity = "1";
  main.style.transform = "translateY(-10px)";
  pills.style.opacity = String(Math.min(1, dt / 0.35));

  const n = Math.min(S2.length, Math.floor((dt / 1.9) * S2.length) + 1);
  let mode = "Wavy";
  let ffs = '"calt" 1';
  if (dt >= 3.25) {{
    mode = "Highlight (ss02)";
    ffs = '"calt" 1, "ss02" 1';
  }} else if (dt >= 2.45) {{
    mode = "Solid (ss01)";
    ffs = '"calt" 1, "ss01" 1';
  }}
  main.style.fontFeatureSettings = ffs;
  badge.textContent = `font-feature-settings: ${{ffs}}`;
  modePill.textContent = mode;
  modePill.className = dt >= 2.45 ? "pill active" : "pill";
  setText(main, S2.slice(0, n), n < S2.length);
}};
</script>
</body>
</html>
"""


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    woff2_b64 = base64.b64encode((ROOT / "dist/PhraseSans.woff2").read_bytes()).decode("ascii")
    html = HTML_TEMPLATE.format(woff2_b64=woff2_b64, w=WIDTH, h=HEIGHT)

    total_frames = int(round(DURATION * FPS))
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME)
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            page.set_content(html, wait_until="load")
            page.evaluate("document.fonts.ready")
            for idx in range(total_frames):
                t = idx / FPS
                page.evaluate(f"window.__setTime({t:.4f})")
                page.screenshot(path=str(tmp_dir / f"f_{idx:04d}.png"), type="png")
            browser.close()

        palette = tmp_dir / "palette.png"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", str(FPS),
                "-i", str(tmp_dir / "f_%04d.png"),
                "-vf", "palettegen=max_colors=128:stats_mode=diff",
                str(palette),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", str(FPS),
                "-i", str(tmp_dir / "f_%04d.png"),
                "-i", str(palette),
                "-lavfi", "paletteuse=dither=sierra2_4a:diff_mode=rectangle",
                "-loop", "0",
                str(OUT),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    print(f"Saved animated demo GIF: {OUT} ({OUT.stat().st_size / 1024:.1f} KiB, {total_frames} frames)")


if __name__ == "__main__":
    main()
