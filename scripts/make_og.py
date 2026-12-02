#!/usr/bin/env python3
"""Генерация OG-картинки static/img/og-office-admin-v3.png (1200x630).

Playwright рендерит HTML-карточку с self-hosted шрифтами из static/fonts/.

Usage: python3 scripts/make_og.py [--executable /usr/bin/chromium]
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "img" / "og-office-admin-v3.png"

CARD = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<style>
@font-face {{
  font-family: 'Onest';
  font-weight: 400 900;
  font-display: swap;
  src: url('file://{root}/static/fonts/onest-cyrillic.woff2') format('woff2');
}}
@font-face {{
  font-family: 'Onest';
  font-weight: 400 900;
  font-display: swap;
  src: url('file://{root}/static/fonts/onest-latin.woff2') format('woff2');
}}
@font-face {{
  font-family: 'Inter';
  font-weight: 400 700;
  font-display: swap;
  src: url('file://{root}/static/fonts/inter-cyrillic.woff2') format('woff2');
}}
@font-face {{
  font-family: 'Inter';
  font-weight: 400 700;
  font-display: swap;
  src: url('file://{root}/static/fonts/inter-latin.woff2') format('woff2');
}}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ width: 1200px; height: 630px; overflow: hidden; }}
body {{
  position: relative;
  background: #F4F1EA;
  color: #1A1A1A;
}}
/* тонкая техническая сетка */
body::before {{
  content: "";
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(26,26,26,.045) 1px, transparent 1px),
    linear-gradient(90deg, rgba(26,26,26,.045) 1px, transparent 1px);
  background-size: 60px 60px;
  pointer-events: none;
}}
.wrap {{
  position: absolute;
  inset: 0;
  padding: 64px 72px;
  display: flex;
  flex-direction: column;
}}
.brand {{
  display: flex;
  align-items: center;
  gap: 28px;
}}
.brand img {{ height: 120px; width: auto; }}
.brand span {{
  font-family: 'Onest', sans-serif;
  font-weight: 700;
  font-size: 96px;
  letter-spacing: -0.02em;
  color: #1A1A1A;
  line-height: 1;
}}
.tagline {{
  margin-top: 56px;
  font-family: 'Inter', sans-serif;
  font-weight: 500;
  font-size: 42px;
  line-height: 1.35;
  color: #6B6B6B;
  max-width: 920px;
}}
.bottom {{
  margin-top: auto;
  display: flex;
  align-items: center;
  gap: 20px;
}}
.bottom .marker {{
  width: 28px;
  height: 28px;
  background: #FF6B00;
  border-radius: 4px;
  flex: none;
}}
.bottom span {{
  font-family: 'Inter', sans-serif;
  font-weight: 600;
  font-size: 32px;
  color: #C2410C;
  letter-spacing: 0.01em;
}}
</style>
</head>
<body>
  <div class="wrap">
    <div class="brand">
      <img src="file://{root}/static/img/logo-mark.svg" alt="">
      <span>office-admin</span>
    </div>
    <div class="tagline">Автоматизация бизнеса и IT-обслуживание в&nbsp;Минске</div>
    <div class="bottom">
      <div class="marker"></div>
      <span>office-admin.by</span>
    </div>
  </div>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--executable", default="/usr/bin/chromium")
    args = ap.parse_args()

    card_path = Path("/tmp/opencode/og-card.html")
    card_path.write_text(CARD.format(root=ROOT), encoding="utf-8")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.executable, headless=True,
                                     args=["--no-sandbox", "--disable-dev-shm-usage", "--force-device-scale-factor=1"])
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        page.goto(card_path.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT), clip={"x": 0, "y": 0, "width": 1200, "height": 630})
        browser.close()

    print(f"OK: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
