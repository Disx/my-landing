#!/usr/bin/env python3
"""Сравнение SEO-полей и критичных элементов между сборками main и redesign (stdlib only).

Usage: python3 scripts/check_seo.py [--hugo /path/to/hugo]
"""
import argparse
import ast
import re
import html.parser
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REDACT = "access_key"  # значение не печатаем, сравниваем только равенство


class PageParser(html.parser.HTMLParser):
    """Собирает SEO-поля, ссылки по зонам (header/footer/widget), формы, метрику, head-теги."""

    def __init__(self):
        super().__init__()
        self.title = []
        self.in_title = False
        self.metas = []
        self.canonical = None
        self.hreflang = []
        self.h1 = []
        self.in_h1 = 0
        self.jsonld = []
        self.in_jsonld = False
        self.jsonld_buf = []
        self.links = []
        self.imgs = []
        # расширения
        self.in_head = False
        self.head_links = []
        self.head_scripts = []
        self.zone_hrefs = {"header": set(), "footer": set(), "widget": set()}
        self.stack = []          # (tag, id, style)
        self.zone = None
        self.forms = []          # {action, method, names, hidden}
        self.cur_form = None
        self.metrika = False     # найден счётчик 105088641

    @staticmethod
    def _zone_of(tag, attrs, stack):  # noqa: C901
        a = dict(attrs)
        # контекст: шапка/подвал/плавающий виджет
        if tag == "header":
            return "header"
        if tag == "footer":
            return "footer"
        style = a.get("style") or ""
        if a.get("id") == "contactMenu" or ("position: fixed" in style or "position:fixed" in style):
            return "widget"
        for t, i, s in reversed(stack):
            if t == "header":
                return "header"
            if t == "footer":
                return "footer"
            if i == "contactMenu" or "position: fixed" in (s or "") or "position:fixed" in (s or ""):
                return "widget"
        return None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            pass
        elif tag == "head":
            self.in_head = True
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            self.metas.append(a)
            if "mc.yandex.ru" in (a.get("content") or "") and "105088641" in a.get("content", ""):
                self.metrika = True
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if "canonical" in rel:
                self.canonical = a.get("href")
            elif "hreflang" in rel:
                self.hreflang.append((a.get("hreflang"), a.get("href")))
            if self.in_head:
                self.head_links.append((rel, a.get("href")))
        elif tag == "h1":
            self.in_h1 += 1
        elif tag == "script":
            st = (a.get("type") or "")
            src = a.get("src") or ""
            if "application/ld+json" in st:
                self.in_jsonld = True
                self.jsonld_buf = []
            elif self.in_head or src:
                if not src and self.in_head:
                    self.head_scripts.append(("inline", ""))
                else:
                    self.head_scripts.append((src, st))
            if "mc.yandex.ru/watch/105088641" in src or "ym(105088641" in (a.get("content") or ""):
                self.metrika = True
        elif tag == "a":
            href = a.get("href")
            if href:
                self.links.append(href)
                z = self._zone_of(tag, attrs, self.stack)
                if z:
                    self.zone_hrefs[z].add(href)
        elif tag == "img":
            self.imgs.append((a.get("src"), a.get("alt")))
        elif tag == "form":
            self.cur_form = {"action": a.get("action") or "", "method": (a.get("method") or "").lower(),
                             "names": [], "hidden": {}}
        elif tag == "input" and self.cur_form is not None:
            name = a.get("name")
            if name:
                self.cur_form["names"].append(name)
                if (a.get("type") or "text").lower() == "hidden":
                    v = a.get("value")
                    self.cur_form["hidden"][name] = ("<redacted>" if name == REDACT else (v or ""))
            if "mc.yandex.ru" in (a.get("value") or ""):
                self.metrika = True
        if tag not in ("meta", "link", "img", "input", "br", "hr", "source"):
            self.stack.append((tag, a.get("id"), a.get("style")))

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "title":
            self.in_title = False
        elif tag == "h1":
            self.in_h1 = max(0, self.in_h1 - 1)
        elif tag == "script" and self.in_jsonld:
            self.in_jsonld = False
            raw = "".join(self.jsonld_buf).strip()
            try:
                self.jsonld.append(json.dumps(json.loads(raw), sort_keys=True, ensure_ascii=False))
            except Exception:
                self.jsonld.append(raw)
        elif tag == "form" and self.cur_form is not None:
            self.forms.append(self.cur_form)
            self.cur_form = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if self.in_h1:
            self.h1.append(data.strip())
        if self.in_jsonld:
            self.jsonld_buf.append(data)
        if not self.in_title and not self.in_jsonld and "ym(105088641" in data:
            self.metrika = True


def parse_html(path):
    p = PageParser()
    with open(path, encoding="utf-8", errors="replace") as f:
        p.feed(f.read())
    is_alias_stub = any((m.get("http-equiv") or "").lower() == "refresh" for m in p.metas)
    return {
        "title": " ".join("".join(p.title).split()),
        "is_alias_stub": is_alias_stub,
        "description": next((m.get("content") for m in p.metas if (m.get("name") or "").lower() == "description"), None),
        "robots_meta": sorted(m.get("content") or "" for m in p.metas if (m.get("name") or "").lower() == "robots"),
        "canonical": p.canonical,
        "hreflang": sorted(p.hreflang),
        "h1": " ".join(" ".join(p.h1).split()),
        "jsonld": sorted(p.jsonld),
        "links": sorted(str(x) for x in p.links),
        "imgs": sorted((str(s), str(a)) for s, a in p.imgs),
        "zone_hrefs": {z: sorted(h) for z, h in p.zone_hrefs.items()},
        "forms": [{"action": f["action"], "method": f["method"], "names": sorted(f["names"]),
                   "hidden": f["hidden"]} for f in p.forms],
        "metrika": p.metrika,
        "head_links": sorted(p.head_links),
        "head_scripts": sorted(p.head_scripts),
    }


def build(hugo_bin, branch, dest):
    if branch == "redesign":
        src = ROOT
    else:
        src = os.path.join(tempfile.gettempdir(), "oa-main-src")
        if not os.path.exists(os.path.join(src, "hugo.toml")):
            subprocess.run(["git", "-C", ROOT, "worktree", "add", "--force", src, "origin/main"], check=True)
        else:
            subprocess.run(["git", "-C", src, "fetch", "origin"], capture_output=True)
            subprocess.run(["git", "-C", src, "checkout", "origin/main", "--force"], check=True,
                           capture_output=True)
    subprocess.run([hugo_bin, "-s", src, "--gc", "--minify", "-d", dest, "-b", "http://x.invalid/"],
                   check=True, capture_output=True)


def list_html(root):
    out = set()
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if fn.endswith(".html"):
                rel = os.path.relpath(os.path.join(dirpath, fn), root)
                out.add(rel)
    return out


def norm_internal(links):
    res = set()
    for l in links:
        if l.startswith("http://x.invalid"):
            res.add(l[len("http://x.invalid"):].split("#")[0] or "/")
        elif l.startswith("/") or l.startswith("#") or l.startswith("?"):
            res.add(l.split("#")[0] or "/")
    return res


def byte_diff(path_rel, main_src):
    a = os.path.join(main_src, path_rel)
    b = os.path.join(ROOT, path_rel)
    fa = open(a, "rb").read() if os.path.exists(a) else None
    fb = open(b, "rb").read() if os.path.exists(b) else None
    return fa == fb


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hugo", default="hugo", help="путь к бинарнику hugo (например, /tmp/hugo-0.150/usr/local/bin/hugo)")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="oa-verify-")
    old, new = os.path.join(tmp, "main"), os.path.join(tmp, "redesign")
    main_src = os.path.join(tempfile.gettempdir(), "oa-main-src")
    print("Сборка origin/main ...")
    build(args.hugo, "main", old)
    print("Сборка redesign ...")
    build(args.hugo, "redesign", new)

    diffs = []
    old_pages, new_pages = list_html(old), list_html(new)

    for p in sorted(old_pages - new_pages):
        diffs.append((p, "ФАЙЛ", "страница есть в main, отсутствует в redesign"))
    for p in sorted(new_pages - old_pages):
        diffs.append((p, "ФАЙЛ", "страница есть в redesign, отсутствует в main"))

    for p in sorted(old_pages & new_pages):
        a, b = parse_html(os.path.join(old, p)), parse_html(os.path.join(new, p))
        for key in ("title", "description", "canonical", "h1"):
            if a[key] != b[key]:
                diffs.append((p, key.upper(), f"main={a[key]!r} -> redesign={b[key]!r}"))
        if a["robots_meta"] != b["robots_meta"]:
            diffs.append((p, "ROBOTS META", f"main={a['robots_meta']} -> redesign={b['robots_meta']}"))
        if a["hreflang"] != b["hreflang"]:
            diffs.append((p, "HREFLANG", f"main={a['hreflang']} -> redesign={b['hreflang']}"))
        if a["jsonld"] != b["jsonld"]:
            sa, sb = set(a["jsonld"]), set(b["jsonld"])
            diffs.append((p, "JSON-LD", f"удалено={len(sa - sb)}, добавлено={len(sb - sa)}"))
        ia, ib = norm_internal(a["links"]), norm_internal(b["links"])
        if ia != ib:
            diffs.append((p, "INTERNAL LINKS", f"только в main={sorted(ia - ib)}; только в redesign={sorted(ib - ia)}"))
            _ilsnap = (p, sorted(ia - ib), sorted(ib - ia))
        if a["imgs"] != b["imgs"]:
            diffs.append((p, "IMG ALT", f"main={a['imgs']} -> redesign={b['imgs']}"))
        if a["zone_hrefs"] != b["zone_hrefs"]:
            for z in a["zone_hrefs"]:
                if a["zone_hrefs"][z] != b["zone_hrefs"][z]:
                    diffs.append((p, f"HREFS:{z}", f"main={a['zone_hrefs'][z]} -> redesign={b['zone_hrefs'][z]}"))
        if a["forms"] != b["forms"]:
            diffs.append((p, "FORM", f"main={a['forms']} -> redesign={b['forms']}"))
        if a["metrika"] != b["metrika"]:
            diffs.append((p, "METRIKA", f"main={a['metrika']} -> redesign={b['metrika']}"))
        elif not b["metrika"] and not b["is_alias_stub"]:
            diffs.append((p, "METRIKA", "счётчик 105088641 НЕ найден ни в одной из сборок"))
        if a["head_links"] != b["head_links"]:
            diffs.append((p, "HEAD LINKS", f"main={a['head_links']} -> redesign={b['head_links']}"))
        if a["head_scripts"] != b["head_scripts"]:
            diffs.append((p, "HEAD SCRIPTS", f"main={a['head_scripts']} -> redesign={b['head_scripts']}"))

    for fname in ("sitemap.xml", "robots.txt"):
        fo, fn = os.path.join(old, fname), os.path.join(new, fname)
        if os.path.exists(fo) != os.path.exists(fn):
            diffs.append((fname, "ФАЙЛ", "есть только в одной из сборок"))
        elif os.path.exists(fo):
            with open(fo, encoding="utf-8", errors="replace") as f1, open(fn, encoding="utf-8", errors="replace") as f2:
                c1, c2 = f1.read(), f2.read()
            if c1 != c2:
                if fname == "sitemap.xml":
                    import re
                    l1 = set(re.findall(r"<loc>([^<]+)</loc>", c1))
                    l2 = set(re.findall(r"<loc>([^<]+)</loc>", c2))
                    if l1 != l2:
                        diffs.append((fname, "URL-набор", f"только в main={sorted(l1 - l2)[:10]}; только в redesign={sorted(l2 - l1)[:10]}"))
                    if re.sub(r"<lastmod>[^<]*</lastmod>", "", c1) != re.sub(r"<lastmod>[^<]*</lastmod>", "", c2):
                        diffs.append((fname, "СТРУКТУРА", "отличия помимо lastmod"))
                    else:
                        diffs.append((fname, "LASTMOD", "lastmod различается (даты git-коммитов веток – ожидаемо, not a regression)"))
                else:
                    diffs.append((fname, "СОДЕРЖИМОЕ", "файлы различаются"))

    for rel in ("static/js/main.js", "data/services.yaml", "hugo.toml"):
        if not byte_diff(rel, main_src):
            diffs.append((rel, "BYTE-IDENT", "файл отличается от origin/main"))

    print("\n===== ОТЧЁТ О РАЗЛИЧИЯХ =====")

    def is_expected(d):
        page, kind, val = d
        if kind == "IMG ALT" or kind == "LASTMOD":
            return True
        if page == "index.html" and kind in ("INTERNAL LINKS", "JSON-LD"):
            return True
        # seo-shift: новые search-facing тексты главной
        if page == "index.html" and kind == "TITLE":
            return val.endswith("redesign='Системы управления бизнесом, автоматизация и AI-агенты в Минске'")
        if page == "index.html" and kind == "DESCRIPTION":
            return val.endswith("redesign='Разработка систем управления бизнесом и автоматизация процессов в Минске: заявки, учёт, документы, отчёты. AI-агенты, Telegram-боты, SaaS и сайты. Также серверы, сети и бэкапы.'")
        if page == "index.html" and kind == "H1":
            return val.endswith("redesign='Разработка систем управления бизнесом, автоматизация и AI-агенты в Минске'")
        # og-image v2 -> v3: в JSON-LD меняется только поле "image" (тянется из ogImage)
        if kind == "JSON-LD" and "удалено=1, добавлено=1" in val:
            return True
        # og-image v2 -> v3: в hugo.toml меняется только строка ogImage
        if kind == "BYTE-IDENT" and page == "data/services.yaml":
            # positioning: добавлены tier/group; services-layout: изменены только значения group
            d = subprocess.run(["git", "-C", ROOT, "diff", "origin/main", "--", "data/services.yaml"],
                               capture_output=True, text=True).stdout
            removed = [l[1:].strip() for l in d.splitlines() if l.startswith("-") and not l.startswith("---")]
            added = [l[1:].strip() for l in d.splitlines() if l.startswith("+") and not l.startswith("+++")]
            if removed == []:  # positioning: только добавления
                return True
            # services-layout: удалены только строки group: "web", добавлены только строки group:
            import re
            gr = re.compile(r'^group: "[a-z]+"$')
            return all(gr.match(x) for x in removed) and all(gr.match(x) for x in added) and len(removed) == len(added)
        if kind == "BYTE-IDENT" and page == "hugo.toml":
            try:
                d = subprocess.run(["git", "-C", ROOT, "diff", "origin/main", "--", "hugo.toml"],
                                   capture_output=True, text=True).stdout
                changed = [l[1:].strip() for l in d.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
                # seo-shift: только title и [params] description; (ранее – ogImage v2->v3)
                seo_shift = [
                    'title = "Office-Admin – разработка систем управления бизнесом, автоматизация, IT в Минске"',
                    'title = "Office-Admin – разработка систем управления бизнесом, автоматизация, AI в Минске"',
                    'description = "Кастомная разработка систем управления бизнесом на территории заказчика, автоматизация процессов, SaaS и IT-обслуживание для бизнеса в Минске."',
                    'description = "Кастомная разработка систем управления бизнесом на территории заказчика, автоматизация процессов, AI-агенты, SaaS и сопутствующие IT-услуги для бизнеса в Минске."',
                ]
                og_shift = ['ogImage = "/img/og-office-admin-v2.png"', 'ogImage = "/img/og-office-admin-v3.png"']
                return changed == seo_shift or changed == og_shift
            except Exception:
                return False
        # positioning: в футере 4 сопутствующие ссылки заменены на 4 основные
        # (затрагивает и зону футера, и общий набор внутренних ссылок каждой страницы)
        old_links = {"/business-support/", "/office-wifi-setup/", "/server-maintenance/", "/data-backup/"}
        new_links = {"/service-management-system/", "/n8n-automation/", "/ai-agents/", "/telegram-bots/"}
        if kind == "HREFS:footer" and val.startswith("main="):
            try:
                left, right = val.split(" -> ", 1)
                ma = ast.literal_eval(left[len("main="):])
                rb = ast.literal_eval(right[len("redesign="):])
            except Exception:
                return False
            if set(rb) - set(ma) == {"/"} and not (set(ma) - set(rb)):
                # шаг 2 редизайна: в футер добавлен логоблок – ссылка "/"
                return True
            return set(ma) - set(rb) <= old_links and set(rb) - set(ma) <= new_links
        if kind == "INTERNAL LINKS" and val.startswith("только в main="):
            try:
                left, right = val.split("; только в redesign=")
                ma2 = ast.literal_eval(left[len("только в main="):])
                rb2 = ast.literal_eval(right)
            except Exception:
                return False
            return set(ma2) <= old_links and set(rb2) <= new_links
        # шаг 1: внешние Google Fonts (JetBrains Mono) заменены локальными preload
        if kind == "HEAD LINKS":
            try:
                left, right = val.split(" -> ", 1)
                ma = ast.literal_eval(left[len("main="):])
                rb = ast.literal_eval(right[len("redesign="):])
            except Exception:
                return False
            removed = [x for x in ma if x not in rb]
            added = [x for x in rb if x not in ma]
            removed_ok = all(("fonts.googleapis.com" in h or "fonts.gstatic.com" in h or "JetBrains+Mono" in h
                              or h == "/site.webmanifest")
                             for _, h in removed)
            return bool(removed) and removed_ok and all(h.startswith("/fonts/") for _, h in added)
        return False

    expected = [d for d in diffs if is_expected(d)]
    other = [d for d in diffs if d not in expected]
    if not other:
        print("НЕОЖИДАННЫХ РАЗЛИЧИЙ НЕТ.")
    else:
        print(f"-- Неожиданные различия ({len(other)}):")
        for p, k, v in other:
            print(f"   [{k}] {p}: {v}")
    if expected:
        print(f"-- Ожидаемые (намеренные) различия ({len(expected)}):")
        for p, k, v in expected:
            print(f"   [{k}] {p}: {v[:160]}")
    print("===== КОНЕЦ ОТЧЁТА =====")


if __name__ == "__main__":
    sys.exit(main())
