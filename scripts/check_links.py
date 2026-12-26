#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查站点内部链接、图片与锚点。用法：python scripts/check_links.py [site]"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

import yaml

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
try:
    SITE_URL = yaml.safe_load(Path("mkdocs.yml").read_text(encoding="utf-8")).get("site_url", "")
except Exception:
    SITE_URL = ""
BASE_PATH = urlparse(SITE_URL).path.rstrip("/")
missing, anchors_missing, checked = [], [], 0
ids_cache = {}


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "a" and "href" in d:
            self.links.append(("a", d["href"]))
        elif tag in ("img", "script", "source") and "src" in d:
            self.links.append(("src", d["src"]))
        elif tag == "link" and "href" in d:
            self.links.append(("src", d["href"]))


def ids_of(path):
    if path not in ids_cache:
        try:
            ids_cache[path] = set(re.findall(r'id="([^"]+)"', path.read_text(encoding="utf-8", errors="ignore")))
        except Exception:
            ids_cache[path] = set()
    return ids_cache[path]


html_files = sorted(SITE.rglob("*.html"))
for html_file in html_files:
    p = P()
    p.feed(html_file.read_text(encoding="utf-8", errors="ignore"))
    for kind, url in p.links:
        if url.startswith(("http://", "https://", "mailto:", "data:", "javascript:", "#")):
            continue
        parsed = urlparse(url)
        path = unquote(parsed.path)
        if not path:
            target = html_file
        else:
            if path.startswith("/"):
                if BASE_PATH and (path == BASE_PATH or path.startswith(BASE_PATH + "/")):
                    path = path[len(BASE_PATH):] or "/"
                target = (SITE / path.lstrip("/")).resolve()
            else:
                target = (html_file.parent / path).resolve()
            if path.endswith("/"):
                target = target / "index.html"
            elif not target.exists() and (target / "index.html").exists():
                target = target / "index.html"
        checked += 1
        if not target.exists():
            missing.append((str(html_file), url))
            continue
        if parsed.fragment and parsed.fragment not in ids_of(target):
            anchors_missing.append((str(html_file), url))

# 整章页拆为小节页后，章首页用 JSON 映射旧锚点到新页面；这里同样验证目标页与目标锚点。
redirect_checked = 0
for html_file in html_files:
    text = html_file.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(
        r'<script type="application/json" id="book-chapter-anchor-map">(.*?)</script>', text, re.S
    ):
        try:
            anchors = json.loads(m.group(1))
        except json.JSONDecodeError:
            missing.append((str(html_file), "book-chapter-anchor-map（JSON 无法解析）"))
            continue
        for anchor, target in anchors.items():
            redirect_checked += 1
            target_file = (html_file.parent / target["page"] / "index.html").resolve()
            if not target_file.exists():
                missing.append((str(html_file), "#%s → %s（目标页不存在）" % (anchor, target["page"])))
            elif target["anchor"] not in ids_of(target_file):
                anchors_missing.append(
                    (str(html_file), "#%s → %s#%s" % (anchor, target["page"], target["anchor"]))
                )

print(
    "检查链接:", checked, "旧锚点跳转:", redirect_checked,
    "缺失:", len(missing), "缺失锚点:", len(anchors_missing),
)
for m in missing[:10]:
    print("  ", m)
for m in anchors_missing[:10]:
    print("  ", m)
if missing or anchors_missing:
    raise SystemExit(1)
