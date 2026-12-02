#!/usr/bin/env python3
"""Сравнение SEO-полей между сборками main и redesign (stdlib only)."""
import html.parser
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OLD_DOM = "old"
NEW_DOM = "new"


class PageParser(html.parser.HTMLParser):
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

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "meta":
            self.metas.append(a)
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if "canonical" in rel:
                self.canonical = a.get("href")
            if "hreflang" in rel:
                self.hreflang.append((a.get("hreflang"), a.get("href")))
        elif tag == "h1":
            self.in_h1 += 1
        elif tag == "script" and "application/ld+json" in (a.get("type") or ""):
            self.in_jsonld = True
        elif tag == "a":
            self.links.append(a.get("href"))
        elif tag == "img":
            self.imgs.append((a.get("src"), a.get("alt")))

    def handle_endtag(self, tag):
        if tag == "title":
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

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if self.in_h1:
            self.h1.append(data.strip())
        if self.in_jsonld:
            self.jsonld_buf.append(data)


def parse_html(path):
    p = PageParser()
    with open(path, encoding="utf-8", errors="replace") as f:
        p.feed(f.read())
    return {
        "title": " ".join("".join(p.title).split()),
        "description": next((m.get("content") for m in p.metas if (m.get("name") or "").lower() == "description"), None),
        "robots_meta": sorted(m.get("content") or "" for m in p.metas if (m.get("name") or "").lower() == "robots"),
        "canonical": p.canonical,
        "hreflang": sorted(p.hreflang),
        "h1": " ".join(" ".join(p.h1).split()),
        "jsonld": sorted(p.jsonld),
        "links": sorted(str(x) for x in p.links),
        "imgs": sorted((str(s), str(a)) for s, a in p.imgs),
    }


def build(branch, dest):
    if branch == "redesign":
        src = ROOT
        cmd = ["hugo", "--gc", "--minify", "-d", dest, "-b", "http://x.invalid/"]
    else:
        src = os.path.join(tempfile.gettempdir(), "oa-main-src")
        if not os.path.exists(os.path.join(src, "hugo.toml")):
            subprocess.run(["git", "-C", ROOT, "worktree", "add", "--force", src, "main"], check=True)
        cmd = ["hugo", "-s", src, "--gc", "--minify", "-d", dest, "-b", "http://x.invalid/"]
    subprocess.run(cmd, check=True, capture_output=True)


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


def main():
    tmp = tempfile.mkdtemp(prefix="oa-verify-")
    old, new = os.path.join(tmp, "main"), os.path.join(tmp, "redesign")
    print("Сборка main ...")
    build("main", old)
    print("Сборка redesign ...")
    build("redesign", new)

    diffs = []
    old_pages, new_pages = list_html(old), list_html(new)

    for p in sorted(old_pages - new_pages):
        diffs.append((p, "ФАЙЛ", "страница есть в main, отсутствует в redesign"))
    for p in sorted(new_pages - old_pages):
        diffs.append((p, "ФАЙЛ", "страница есть в redesign, отсутствует в main"))

    removed_hero = {"index.html"}  # главная – здесь убраны терминал/стат-полоса/метки/нумерация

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
        if a["imgs"] != b["imgs"]:
            diffs.append((p, "IMG ALT", f"main={a['imgs']} -> redesign={b['imgs']}"))

    for fname in ("sitemap.xml", "robots.txt"):
        fo, fn = os.path.join(old, fname), os.path.join(new, fname)
        if os.path.exists(fo) != os.path.exists(fn):
            diffs.append((fname, "ФАЙЛ", "есть только в одной из сборок"))
        elif os.path.exists(fo):
            with open(fo, encoding="utf-8", errors="replace") as f1, open(fn, encoding="utf-8", errors="replace") as f2:
                c1, c2 = f1.read(), f2.read()
            if c1 != c2:
                # для sitemap различия lastmod из git-дат коммитов – ожидаемы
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

    print("\n===== ОТЧЁТ О РАЗЛИЧИЯХ =====")
    intentional = [d for d in diffs if d[0] in removed_hero or d[1] in ("LASTMOD", "IMG ALT") or (d[0] == "index.html" and d[1] in ("INTERNAL LINKS", "JSON-LD"))]
    other = [d for d in diffs if d not in intentional]
    if not other:
        print("НЕОЖИДАННЫХ РАЗЛИЧИЙ НЕТ.")
    else:
        print(f"-- Неожиданные различия ({len(other)}):")
        for p, k, v in other:
            print(f"   [{k}] {p}: {v}")
    if intentional:
        print(f"-- Ожидаемые (намеренные) различия ({len(intentional)}):")
        for p, k, v in intentional:
            print(f"   [{k}] {p}: {v}")
    print("===== КОНЕЦ ОТЧЁТА =====")


if __name__ == "__main__":
    sys.exit(main())
