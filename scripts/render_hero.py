#!/usr/bin/env python3
"""Composite the official LingoDew logo + Phrase Sans wordmark onto the pixel-art hero banner."""

from __future__ import annotations

import base64
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
RAW_ART = Path(
    "/Users/sha/.gemini/antigravity/brain/6bcb8a42-be2c-4391-9275-7b3f3f1f04b5/hero_art_raw_1798022819030.jpg"
)
OUT = ROOT / "docs/assets/phrase-sans.png"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    art_b64 = base64.b64encode(RAW_ART.read_bytes()).decode("ascii")
    nunito_b64 = base64.b64encode(
        Path("/Users/sha/Desktop/github/lingodew/apps/mobile/assets/fonts/Nunito-Variable.ttf").read_bytes()
    ).decode("ascii")
    hanken_b64 = base64.b64encode(
        Path("/Users/sha/Desktop/github/lingodew/apps/mobile/assets/fonts/HankenGrotesk-Variable.ttf").read_bytes()
    ).decode("ascii")

    # Official LingoDew Dewdrop paths from apps/web/src/ui/brand.tsx
    dew_body = "M560 87C590 84 606 108 620 141C660 235 740 345 800 450C835 520 848 590 846 650C846 830 720 944 520 944C330 944 195 840 192 660C186 540 260 410 360 270C430 172 500 100 560 87Z"
    dew_band = "M170 715C300 835 420 852 520 852C650 852 770 800 870 672V960H170Z"

    # Build a crisp pixel-styled 3-color wave SVG under "Phrase Sans"
    wave_points = []
    x0 = 0
    step = 24
    y_mid = 16
    amp = 9
    for i in range(34):
        x = x0 + i * step
        y = y_mid + (-amp if i % 2 == 0 else amp)
        wave_points.append((x, y))

    def seg_path(pts):
        d = f"M {pts[0][0]} {pts[0][1]}"
        for i in range(len(pts) - 1):
            mx = (pts[i][0] + pts[i + 1][0]) / 2
            my = (pts[i][1] + pts[i + 1][1]) / 2
            d += f" Q {pts[i][0]} {pts[i][1]} {mx} {my}"
        d += f" L {pts[-1][0]} {pts[-1][1]}"
        return d

    # 3 smooth connected wave segments: Blue -> Purple -> Amber
    blue_d = seg_path(wave_points[0:12])
    purple_d = seg_path(wave_points[11:23])
    amber_d = seg_path(wave_points[22:34])

    html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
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
body {{
  width: 2000px;
  height: 667px;
  overflow: hidden;
  position: relative;
  font-family: "NunitoVar", -apple-system, BlinkMacSystemFont, sans-serif;
  background: #141944;
}}
.bg {{
  position: absolute;
  inset: 0;
  width: 2000px;
  height: 667px;
  object-fit: cover;
  object-position: 62% 54%;
}}
.scrim {{
  position: absolute;
  inset: 0;
  background: linear-gradient(
    90deg,
    rgba(14, 18, 56, 0.72) 0%,
    rgba(16, 21, 64, 0.45) 38%,
    rgba(16, 21, 64, 0.0) 60%
  );
}}
.lockup {{
  position: absolute;
  left: 112px;
  top: 50%;
  transform: translateY(-50%);
  display: flex;
  flex-direction: column;
  gap: 20px;
  z-index: 2;
}}
.brand-row {{
  display: flex;
  align-items: center;
  gap: 24px;
}}
.brand-name {{
  font-family: "NunitoVar", sans-serif;
  font-size: 90px;
  font-weight: 800;
  letter-spacing: -0.03em;
  color: #ffffff;
  line-height: 1;
  text-shadow: 0 6px 24px rgba(10, 14, 48, 0.55);
}}
.title-wrap {{
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.title {{
  font-family: "HankenVar", sans-serif;
  font-size: 136px;
  font-weight: 800;
  letter-spacing: -0.04em;
  color: #ffffff;
  line-height: 0.96;
  text-shadow: 0 8px 30px rgba(10, 14, 48, 0.6);
}}
.url-pill {{
  margin-top: 10px;
  font-family: "HankenVar", sans-serif;
  display: inline-flex;
  align-items: center;
  gap: 14px;
  width: fit-content;
  padding: 12px 26px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.14);
  border: 1.5px solid rgba(255, 255, 255, 0.30);
  backdrop-filter: blur(8px);
  color: #f3f7ff;
  font-size: 31px;
  font-weight: 700;
  letter-spacing: -0.015em;
}}
.url-dots {{
  display: inline-flex;
  gap: 8px;
}}
.url-dots i {{
  display: block;
  width: 12px;
  height: 12px;
  border-radius: 50%;
}}
</style>
</head>
<body>
  <img class="bg" src="data:image/jpeg;base64,{art_b64}" alt="">
  <div class="scrim"></div>
  <div class="lockup">
    <div class="brand-row">
      <svg width="94" height="94" viewBox="70 66 900 900">
        <defs><clipPath id="dew-clip"><path d="{dew_body}"/></clipPath></defs>
        <path d="{dew_body}" fill="#5bb8e7"/>
        <path d="{dew_band}" fill="#2a8dbf" clip-path="url(#dew-clip)"/>
        <ellipse cx="365" cy="578" rx="40" ry="54" fill="#1b5b84"/>
        <circle cx="356" cy="553" r="15" fill="#fff"/>
        <g fill="none" stroke="#1b5b84" stroke-width="20" stroke-linecap="round">
          <path d="M604 596C625 562 667 562 688 596"/>
          <path d="M459 668C486 693 516 690 530 659"/>
        </g>
      </svg>
      <span class="brand-name">LingoDew</span>
    </div>
    <div class="title-wrap">
      <div class="title">Phrase Sans</div>
      <svg width="796" height="34" viewBox="0 0 796 34" fill="none">
        <path d="{blue_d}" stroke="#38A3FF" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="{purple_d}" stroke="#B86BFF" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="{amber_d}" stroke="#FFB02E" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
    </div>
    <div class="url-pill">
      <span class="url-dots">
        <i style="background:#38A3FF"></i>
        <i style="background:#B86BFF"></i>
        <i style="background:#FFB02E"></i>
      </span>
      <span>lingodew.com/phrase-sans</span>
    </div>
  </div>
</body>
</html>"""

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME)
        page = browser.new_page(viewport={"width": 2000, "height": 667}, device_scale_factor=1)
        page.set_content(html, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(OUT), type="png")
        browser.close()

    print(f"Saved hero banner: {OUT} ({OUT.stat().st_size / 1024:.1f} KiB)")


if __name__ == "__main__":
    main()
