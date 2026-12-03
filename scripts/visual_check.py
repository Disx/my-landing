#!/usr/bin/env python3
"""Визуально-техническая проверка редизайна office-admin.by (Playwright + system chromium).

Запускает hugo server на свободном порте, открывает страницы в трёх вьюпортах,
делает скриншоты в .visual/ и прогоняет автоматические проверки.

Usage: python3 scripts/visual_check.py [--executable /usr/bin/chromium]
"""
import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".visual"

VIEWPORTS = {"1440x900": (1440, 900), "768x1024": (768, 1024), "390x844": (390, 844), "360x740": (360, 740)}

EXTERNAL_HOSTS_BAD = ("fonts.googleapis.com", "fonts.gstatic.com", "cdn.", "unpkg", "jsdelivr", "cdnjs")


def free_port():
    s = socket.socket()
    s.bind(("", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def pick_pages():
    content = ROOT / "content"
    services = sorted(p for p in content.iterdir() if p.is_dir() and (p / "_index.md").exists()
                      and p.name not in ("blog", "reviews", "documents", "privacy-policy"))
    articles = sorted((content / "blog").glob("*.md"))
    pages = [
        ("home", "/"),
        ("service", f"/{services[0].name}/" if services else "/business-support/"),
        ("blog-list", "/blog/"),
        ("article", f"/blog/{articles[0].stem}/" if articles else "/blog/"),
        ("reviews", "/reviews/"),
    ]
    return pages


def ratio(rgb1, rgb2):
    def lum(c):
        def f(v):
            v = v / 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = c
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    l1, l2 = lum(rgb1), lum(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def parse_rgb(s):
    import re
    m = re.findall(r"[\d.]+", s)
    if not m:
        return None
    vals = [float(x) for x in m[:3]] + ([float(m[3])] if len(m) > 3 and m[3] != "0" else [1.0])
    return tuple(vals)


def run_checks(page, name, vp, failures):
    # 1. horizontal overflow
    sw = page.evaluate("document.documentElement.scrollWidth")
    cw = page.evaluate("document.documentElement.clientWidth")
    if sw > cw + 1:
        # найти виновника
        culprits = page.evaluate("""() => {
            const cw = document.documentElement.clientWidth;
            const out = [];
            document.querySelectorAll('*').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.right > cw + 1 && r.width > 10) out.push(el.tagName + '.' + (el.className || '').toString().slice(0, 40) + ' right=' + Math.round(r.right));
            });
            return out.slice(0, 5);
        }""")
        failures.append(f"[{name}/{vp}] horizontal overflow: scrollWidth={sw} clientWidth={cw}; {culprits}")

    # 2. fonts loaded
    fonts_ok = page.evaluate("""async () => {
        await document.fonts.ready;
        return {
            onest: document.fonts.check('16px Onest'),
            inter: document.fonts.check('16px Inter'),
            h1ff: getComputedStyle(document.querySelector('h1') || document.body).fontFamily,
        };
    }""")
    if not fonts_ok["onest"]:
        failures.append(f"[{name}/{vp}] шрифт Onest не загрузился")
    if not fonts_ok["inter"]:
        failures.append(f"[{name}/{vp}] шрифт Inter не загрузился")
    if not fonts_ok["h1ff"].strip().startswith('"Onest"') and not fonts_ok["h1ff"].strip().startswith("Onest"):
        failures.append(f"[{name}/{vp}] h1 font-family = {fonts_ok['h1ff']!r}, ожидался Onest")

    # 3. contrast + white-on-orange
    contrast_fail = page.evaluate("""() => {
        function parse(s){ const m = s.match(/[\\d.]+/g); if(!m) return null;
            const a = m.length>3 && parseFloat(m[3])>0 ? parseFloat(m[3]) : (m.length>3?0:1);
            return [parseFloat(m[0]), parseFloat(m[1]), parseFloat(m[2]), a]; }
        function lum(c){ const f=v=>{v/=255; return v<=0.04045? v/12.92 : Math.pow((v+0.055)/1.055,2.4)};
            return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2]); }
        function bgOf(el){
            let n = el;
            while(n && n !== document.documentElement){
                const bg = parse(getComputedStyle(n).backgroundColor);
                if(bg && bg[3] > 0.85) return bg.slice(0,3);
                n = n.parentElement;
            }
            return [255,255,255];
        }
        const bad = [];
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        let node;
        while((node = walker.nextNode())){
            const t = node.textContent.trim();
            if(!t) continue;
            const el = node.parentElement;
            if(!el) continue;
            const cs = getComputedStyle(el);
            if(cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
            const r = el.getBoundingClientRect();
            if(r.width < 2 || r.height < 2) continue;
            const fg = parse(cs.color);
            if(!fg || fg[3] < 0.9) continue;
            const bg = bgOf(el);
            const f1 = lum(fg.slice(0,3)), f2 = lum(bg);
            const ratio = (Math.max(f1,f2)+0.05)/(Math.min(f1,f2)+0.05);
            const px = parseFloat(cs.fontSize);
            const bold = parseInt(cs.fontWeight) >= 600;
            const large = px >= 24 || (px >= 18.66 && bold);
            const min = large ? 3 : 4.5;
            const isWhite = fg[0]>230 && fg[1]>230 && fg[2]>230;
            const isOrangeBg = Math.abs(bg[0]-255)<25 && Math.abs(bg[1]-107)<35 && Math.abs(bg[2]-0)<40;
            if(ratio < min || (isWhite && isOrangeBg)) {
                bad.push(el.tagName+'.'+(el.className||'').toString().slice(0,30)+' fg='+fg.slice(0,3).join(',')+' bg='+bg.join(',')+' ratio='+ratio.toFixed(2)+(isWhite&&isOrangeBg?' WHITE-ON-ORANGE':''));
            }
        }
        return bad.slice(0, 8);
    }""")
    for f in contrast_fail:
        failures.append(f"[{name}/{vp}] contrast: {f}")

    # 4. broken images / console errors checked via listeners; 5. viewport-specific
    if vp == "360x740":
        line = page.evaluate("""() => {
            const b = document.querySelector('.site-header .brand');
            const t = document.querySelector('.nav-toggle');
            if(!b || !t) return {ok:false, why:'нет .brand или .nav-toggle'};
            const rb = b.getBoundingClientRect(), rt = t.getBoundingClientRect();
            const sameLine = rb.top < rt.bottom && rt.top < rb.bottom && rb.right <= rt.left + 1;
            const headerH = document.querySelector('.site-header').getBoundingClientRect().height;
            return {ok: sameLine && rt.bottom <= headerH + 1, why: 'brand.right='+Math.round(rb.right)+' toggle.left='+Math.round(rt.left)+' headerH='+Math.round(headerH)};
        }""")
        if not line["ok"]:
            failures.append(f"[{name}/{vp}] логотип и кнопка меню не на одной строке: {line['why']}")
    else:
        vis = page.evaluate("""() => {
            const out = [];
            const vh = window.innerHeight;
            const h1 = document.querySelector('h1');
            if (h1) {
                const r = h1.getBoundingClientRect();
                if (r.top < 0 || r.bottom > vh) out.push('h1 не виден целиком без скролла (top='+Math.round(r.top)+', bottom='+Math.round(r.bottom)+', vh='+vh+')');
            }
            const cta = document.querySelector('.hero .btn, article .btn');
            if (cta && location.pathname === '/') {
                const r = cta.getBoundingClientRect();
                if (r.top < 0 || r.bottom > vh) out.push('CTA не виден целиком без скролла (bottom='+Math.round(r.bottom)+', vh='+vh+')');
            }
            return out;
        }""")
        for f in vis:
            failures.append(f"[{name}/{vp}] {f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--executable", default="/usr/bin/chromium")
    args = ap.parse_args()

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    OUT.mkdir(exist_ok=True)
    proc = subprocess.Popen(
        ["hugo", "server", "-D", "--port", str(port), "--bind", "127.0.0.1", "--baseURL", f"http://127.0.0.1:{port}/"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        import urllib.request
        for _ in range(120):
            time.sleep(0.5)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
        else:
            print("hugo server не поднялся")
            return 1

        pages = pick_pages()
        print(f"Страницы: {[p[0] + ' -> ' + p[1] for p in pages]}")
        failures = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.executable, headless=True,
                                         args=["--no-sandbox", "--disable-dev-shm-usage"])
            for vname, (w, h) in VIEWPORTS.items():
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                console_errors, bad_responses, ext_reqs = [], [], []
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("response", lambda r: bad_responses.append(f"{r.status} {r.url}")
                        if r.status >= 400 else (ext_reqs.append(r.url)
                        if any(b in r.url for b in EXTERNAL_HOSTS_BAD) or (r.url.startswith("http") and "127.0.0.1" not in r.url and "localhost" not in r.url) else None))
                for pname, url in pages:
                    page.goto(base + url, wait_until="networkidle")
                    page.wait_for_timeout(700)  # reveal-анимации
                    run_checks(page, pname, vname, failures)
                    # прокрутка по странице (instant, с паузами), чтобы IntersectionObserver раскрыл .reveal
                    page.evaluate("""async () => { await new Promise(res => {
                        let y = 0;
                        const step = () => { y += 700; window.scrollTo({top: y, behavior: 'instant'});
                            if (y < document.body.scrollHeight) setTimeout(step, 130);
                            else { window.scrollTo({top: 0, behavior: 'instant'}); setTimeout(res, 300); } };
                        step(); }); }""")
                    page.wait_for_timeout(400)
                    page.screenshot(path=str(OUT / f"{pname}-{vname}-full.png"), full_page=True)
                    page.screenshot(path=str(OUT / f"{pname}-{vname}-fold.png"))
                    # скрин секции услуг (для ревью макета)
                    if pname == "home":
                        try:
                            sec = page.query_selector("#uslugi")
                            box = sec.bounding_box()
                            if box:
                                page.screenshot(path=str(OUT / f"services-{vname}.png"),
                                                clip={"x": 0, "y": box["y"], "width": w, "height": min(box["height"], 3000)})
                        except Exception:
                            pass
                    # битые картинки
                    broken = page.evaluate("""() => [...document.images].filter(i => i.complete && i.naturalWidth === 0).map(i => i.src)""")
                    for b in broken:
                        failures.append(f"[{pname}/{vname}] битая картинка: {b}")
                if console_errors:
                    failures.append(f"[viewport {vname}] console errors: {console_errors[:3]}")
                for r in bad_responses:
                    failures.append(f"[viewport {vname}] HTTP>=400: {r}")
                for r in ext_reqs:
                    failures.append(f"[viewport {vname}] внешний запрос: {r}")
                ctx.close()
            browser.close()

        print("\n===== РЕЗУЛЬТАТЫ ПРОВЕРОК =====")
        if not failures:
            print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
        else:
            for f in failures:
                print("FAIL:", f)
        print(f"Скриншоты: {OUT}/")
        return 0 if not failures else 2
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
