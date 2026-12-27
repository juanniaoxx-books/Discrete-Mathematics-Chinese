#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成站点内容：章首页、按小节分页的正文、完整目录、术语表、封面统计与导航。

项目根目录需有 book.yml（章节与卷的注册表），用法：
    python scripts/build_site.py
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CHAPTERS_DIR = DOCS / "chapters"
IMAGES_SRC = ROOT / "images"
IMAGES_OUT = DOCS / "images"
DATA = ROOT / "data"

H_RE = re.compile(r'^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$')
ID_RE = re.compile(r'[ \t]*\{#([^}]+)\}[ \t]*$')
FIG_RE = re.compile(r'^(?P<indent>[ ]{0,8})!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+"[^"]*")?\)[ \t]*$')
CAP_RE = re.compile(r'^(?P<indent>[ ]{0,8})\*(?P<cap>.+?)\*[ \t]*$')
CAPONLY_RE = re.compile(r'^(?P<indent>[ ]{0,8})\*(?P<cap>图\s*(?:第\s*)?\d+(?:\.\d+)?[^*\n]*)\*[ \t]*$')
TABLE_RE = re.compile(r'^[ \t]*\|?[\s:|-]*-{3,}[\s:|-]*$')
SEC_RE = re.compile(r'^(?:\d+|[A-Z])\.\d+')
H2_ID_RE = re.compile(r'^##\s+(.*?)\s+\{#([^}\s]+)\}\s*$')
HEADING_ID_RE = re.compile(r'^#{1,6}\s+.*\{#([^}]+)\}\s*$')
FENCE = chr(96) * 3


def load_book():
    cfg = yaml.safe_load((ROOT / "book.yml").read_text(encoding="utf-8"))
    return cfg


def chapter_slug(ch):
    return ch.get("slug") or ("ch%02d" % ch["num"])


def chapter_label(ch):
    return ch.get("label") or ("第 %d 章" % ch["num"])


def chapter_kind(ch):
    return ch.get("kind", "chapter")


def make_slug(text):
    t = text.lower().strip()
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"[^\w\-]", "", t)
    t = re.sub(r"-{2,}", "-", t).strip("-")
    return t or "section"


def cjk_count(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def caption_math_to_parens(text):
    """图题中的公式写成 $...$，输出 HTML 前改为 MathJax 的 \\(...\\) 分隔符。"""
    return re.sub(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$(?!\$)", r"\\(\1\\)", text)


def fmt_words(n):
    return "约 %.1f 万字" % (n / 10000) if n >= 10000 else "约 %d 字" % n


def transform_chapter(ch):
    src = ROOT / ch["src"]
    lines = src.read_text(encoding="utf-8").splitlines()
    for k in range(len(lines) - 1):
        if lines[k].startswith("> 原书章节") and lines[k + 1].startswith("> 术语约定"):
            lines[k] = lines[k] + "  "

    body = "\n".join(lines)
    stats = {
        "cjk": cjk_count(body),
        "figures": len(re.findall(r"!\[[^\]]*\]\([^)]+\)", body)),
        "tables": sum(1 for ln in lines if "|" in ln and TABLE_RE.match(ln)),
    }

    out, sections, used = [], [], {}
    in_fence = False

    def unique(slug):
        if slug not in used:
            used[slug] = 1
            return slug
        used[slug] += 1
        return "%s-%d" % (slug, used[slug])

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith(FENCE) or stripped.startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            i += 1
            continue

        if not in_fence:
            m = FIG_RE.match(line)
            if m:
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                cap, cap_line = None, None
                if j < len(lines):
                    cm = CAP_RE.match(lines[j])
                    if cm:
                        cap, cap_line = cm.group("cap").strip(), j
                raw_src = m.group("src")
                src_path = raw_src if raw_src.startswith(("http://", "https://", "/")) else "../../" + raw_src
                indent = m.group("indent") or ""
                alt = html.escape(m.group("alt"), quote=True)
                out.append(indent + '<figure class="book-figure">')
                out.append(indent + '  <img class="zoomable" src="%s" alt="%s" loading="lazy" decoding="async">' % (src_path, alt))
                if cap:
                    out.append(indent + "  <figcaption>%s</figcaption>" % html.escape(caption_math_to_parens(cap)))
                out.append(indent + "</figure>")
                i = (cap_line + 1) if cap_line is not None else i + 1
                continue

            cm = CAPONLY_RE.match(line)
            if cm:
                indent = cm.group("indent") or ""
                out.append(indent + '<p class="book-caption">%s</p>' % html.escape(caption_math_to_parens(cm.group("cap").strip())))
                i += 1
                continue

            hm = H_RE.match(line)
            if hm:
                level = len(hm.group(1))
                text = hm.group(2).strip()
                explicit = ID_RE.search(text)
                if explicit:
                    anchor = explicit.group(1)
                    text = ID_RE.sub("", text).strip()
                else:
                    anchor = unique(make_slug(text))
                if level == 1:
                    mm = re.match(r"^第\s*(\d+)\s*章\s*(.*)$", text)
                    if mm:
                        text = "第 %s 章　%s" % (mm.group(1), mm.group(2).strip())
                    out.append("# %s {#%s}" % (text, anchor))
                    out.append("")
                    kind_en = "Appendix A" if chapter_kind(ch) == "appendix" else ("Chapter %s" % ch["num"])
                    out.append('<div class="chap-en">%s · %s</div>' % (kind_en, html.escape(ch["en"])))
                    out.append("")
                    parts = ["图 %d" % stats["figures"]] if stats["figures"] else []
                    if stats["tables"]:
                        parts.append("表 %d" % stats["tables"])
                    metrics = " · ".join(parts) if parts else "无图表"
                    out.append(
                        '<div class="chap-meta"><span>%s</span><span>阅读约 %d 分钟</span>'
                        "<span>%s</span></div>"
                        % (fmt_words(stats["cjk"]), max(1, round(stats["cjk"] / 430)), metrics)
                    )
                    i += 1
                    continue
                if level == 2:
                    sections.append({"level": 2, "text": text, "anchor": anchor})
                out.append("%s %s {#%s}" % ("#" * level, text, anchor))
                i += 1
                continue

        out.append(line)
        i += 1

    return "\n".join(out), sections, stats


def heading_plain(text):
    """用于浏览器标题、导航和翻页标签的纯文本标题。"""
    return re.sub(r"\s+", " ", re.sub(r"\$(.+?)\$", r"\1", text).replace("\\", "")).strip()


def page_identity(title, index):
    """返回 (网址片段, 页面类型, 所属编号节)。"""
    m = re.match(r"^(\d+)\.(\d+)\s+", title)
    if m:
        key = "%d-%d" % (int(m.group(1)), int(m.group(2)))
        return key, "section", key
    m = re.match(r"^习题\s+(\d+)\.(\d+)\s*$", title)
    if m:
        key = "%d-%d" % (int(m.group(1)), int(m.group(2)))
        return key + "-exercises", "exercise", key
    end_slugs = {
        "关键术语与结论": "key-terms",
        "关键术语和结论": "key-terms",
        "关键术语与结果": "key-terms",
        "关键术语和结果": "key-terms",
        "复习题": "review",
        "补充练习": "supplementary",
        "补充习题": "supplementary",
        "计算机项目": "computer-projects",
        "计算与探索": "exploration",
        "计算与探究": "exploration",
        "写作项目": "writing-projects",
    }
    return end_slugs.get(heading_plain(title), "part-%02d" % index), "backmatter", None


def split_chapter(md):
    """把生成后的整章 Markdown 按原书 H2（编号节、习题、章末专题）切开。"""
    lines = md.splitlines()
    starts, in_fence = [], False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(FENCE) or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("## "):
            starts.append(i)
    if not starts:
        raise ValueError("章节中没有找到任何 H2 小节")
    pieces = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        m = H2_ID_RE.match(lines[start])
        if not m:
            raise ValueError("小节标题缺少显式锚点：%s" % lines[start][:100])
        pieces.append((m.group(1).strip(), m.group(2), "\n".join(lines[start:end]).strip()))
    return "\n".join(lines[:starts[0]]).strip(), pieces


def promote_headings(md):
    """独立小节页以原来的 H2 为 H1，其余标题同步上提一级。"""
    out, in_fence = [], False
    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith(FENCE) or stripped.startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence and re.match(r"^#{2,6}[ \t]+", line):
            line = line[1:]
        out.append(line)
    return "\n".join(out)


def heading_anchors(md):
    out, in_fence = [], False
    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith(FENCE) or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if not in_fence:
            m = HEADING_ID_RE.match(line)
            if m:
                out.append(m.group(1))
    return out


def page_meta(counts):
    parts = [fmt_words(counts["cjk"]), "阅读约 %d 分钟" % max(1, round(counts["cjk"] / 430))]
    if counts["figures"]:
        parts.append("图 %d" % counts["figures"])
    if counts["tables"]:
        parts.append("表 %d" % counts["tables"])
    return '<div class="chap-meta section-meta">%s</div>' % "".join("<span>%s</span>" % p for p in parts)


def chapter_part_cards(pages):
    """章首页的小节卡片：正文与同节习题并排，章末专题集中列出。"""
    rows = ['<div class="chapter-map-note">全章正文与习题已按小节分页，当前页只加载本小节内容。'
            "可按原书顺序阅读，也可直接跳到需要的小节。</div>",
            '<nav class="chapter-parts" aria-label="本章分节阅读">']
    ends, i = [], 0
    while i < len(pages):
        page = pages[i]
        if page["kind"] == "section":
            title = page["title"]
            m = re.match(r"^(\d+\.\d+)\s+(.*)$", title)
            no, name = m.groups() if m else ("", title)
            name_html = html.escape(caption_math_to_parens(name))
            after = pages[i + 1] if i + 1 < len(pages) and pages[i + 1]["kind"] == "exercise" else None
            exercise = ""
            if after and after["section_key"] == page["section_key"]:
                exercise = ('<a class="chapter-part-ex" href="%s/">%s <span aria-hidden="true">→</span></a>'
                            % (after["slug"], html.escape(heading_plain(after["title"]))))
                i += 1
            rows.append('<div class="chapter-part-pair">')
            rows.append('<a class="chapter-part-main" href="%s/">'
                        '<span class="part-no">%s</span><span class="part-title">%s</span>'
                        '<span class="part-kind">正文</span></a>'
                        % (page["slug"], html.escape(no), name_html))
            if exercise:
                rows.append(exercise)
            rows.append("</div>")
        elif page["kind"] == "exercise":
            rows.append('<div class="chapter-part-pair chapter-part-orphan">'
                        '<a class="chapter-part-ex" href="%s/">%s <span aria-hidden="true">→</span></a></div>'
                        % (page["slug"], html.escape(heading_plain(page["title"]))))
        else:
            ends.append(page)
        i += 1
    rows.append("</nav>")
    if ends:
        rows.append('<div class="chapter-end-links" aria-label="章末内容">')
        for page in ends:
            rows.append('<a class="chapter-part-end" href="%s/">%s <span aria-hidden="true">→</span></a>'
                        % (page["slug"], html.escape(caption_math_to_parens(heading_plain(page["title"])))))
        rows.append("</div>")
    return "\n".join(rows)


def relative_href(record, target):
    """分页文件之间的相对地址，不依赖部署子路径。"""
    same_chapter = record["chapter_num"] == target["chapter_num"]
    if same_chapter:
        if record["kind"] == "overview":
            return "./" if target["kind"] == "overview" else target["slug"] + "/"
        return "../" if target["kind"] == "overview" else "../" + target["slug"] + "/"
    if record["kind"] == "overview":
        return "../%s/%s" % (target["chapter_slug"], "" if target["kind"] == "overview" else target["slug"] + "/")
    return "../../%s/%s" % (target["chapter_slug"], "" if target["kind"] == "overview" else target["slug"] + "/")


def pager_html(record, previous, following):
    links = []
    if previous:
        links.append('<a class="section-pager__link section-pager__prev" href="%s">'
                     '<span>上一页 <span aria-hidden="true">←</span></span><strong>%s</strong></a>'
                     % (relative_href(record, previous), html.escape(heading_plain(previous["title"]))))
    else:
        links.append('<span class="section-pager__empty"></span>')
    if following:
        links.append('<a class="section-pager__link section-pager__next" href="%s">'
                     '<span>下一页 <span aria-hidden="true">→</span></span><strong>%s</strong></a>'
                     % (relative_href(record, following), html.escape(heading_plain(following["title"]))))
    else:
        links.append('<span class="section-pager__empty"></span>')
    return '\n\n<nav class="section-pager" aria-label="章节翻页">\n%s\n</nav>' % "\n".join(links)


def write_chapters(book):
    # docs/chapters 完全由本脚本生成；清掉旧的整章 Markdown，避免与新目录冲突。
    if CHAPTERS_DIR.exists():
        shutil.rmtree(CHAPTERS_DIR)
    CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)
    info, records = {}, []
    for ch in book["chapters"]:
        md, sections, stats = transform_chapter(ch)
        intro, raw_parts = split_chapter(md)
        chapter_dir = CHAPTERS_DIR / chapter_slug(ch)
        chapter_dir.mkdir(parents=True, exist_ok=True)
        pages, seen, seen_anchors = [], set(), set()
        for idx, (title, anchor, raw) in enumerate(raw_parts, 1):
            slug, kind, section_key = page_identity(title, idx)
            if slug in seen:
                raise ValueError("重复的小节网址：%s %s" % (chapter_slug(ch), slug))
            seen.add(slug)
            page = {
                "chapter_num": ch["num"],
                "chapter_slug": chapter_slug(ch),
                "chapter_label": chapter_label(ch),
                "chapter_zh": ch["zh"],
                "title": title,
                "anchor": anchor,
                "slug": slug,
                "kind": kind,
                "section_key": section_key,
                "raw": raw,
            }
            pages.append(page)
            for heading_id in heading_anchors(raw):
                if heading_id in seen_anchors:
                    raise ValueError("章内锚点重复：%s %s" % (chapter_slug(ch), heading_id))
                seen_anchors.add(heading_id)
        overview = {
            "chapter_num": ch["num"],
            "chapter_slug": chapter_slug(ch),
            "chapter_label": chapter_label(ch),
            "chapter_zh": ch["zh"],
            "title": "%s　%s" % (chapter_label(ch), ch["zh"]),
            "kind": "overview",
            "slug": None,
            "raw": intro,
        }
        records.extend([overview] + pages)
        info[ch["num"]] = {
            "sections": sections,
            "stats": stats,
            "pages": pages,
            "section_pages": {p["anchor"]: p for p in pages if p["kind"] == "section"},
        }

    for idx, record in enumerate(records):
        previous = records[idx - 1] if idx > 0 else None
        following = records[idx + 1] if idx + 1 < len(records) else None
        if record["kind"] == "overview":
            # 旧的整章网址如 /chapters/ch01/#11-命题逻辑 在浏览器中跳到新小节页。
            anchor_map = {}
            for page in records:
                if page["chapter_num"] != record["chapter_num"] or page["kind"] == "overview":
                    continue
                for heading_id in heading_anchors(page["raw"]):
                    anchor_map[heading_id] = {"page": page["slug"] + "/", "anchor": heading_id}
            payload = json.dumps(anchor_map, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
            md = "---\ntitle: %s\n---\n\n%s" % (
                json.dumps(heading_plain(record["title"]), ensure_ascii=False),
                "\n\n".join([
                    record["raw"],
                    chapter_part_cards(info[record["chapter_num"]]["pages"]),
                    '<script type="application/json" id="book-chapter-anchor-map">%s</script>' % payload,
                ]),
            )
            path = CHAPTERS_DIR / record["chapter_slug"] / "index.md"
        else:
            promoted = promote_headings(record["raw"])
            lines = promoted.splitlines()
            if not lines or not lines[0].startswith("# "):
                raise ValueError("小节页缺少标题：%s/%s" % (record["chapter_slug"], record["slug"]))
            heading, rest = lines[0], "\n".join(lines[1:]).lstrip("\n")
            counts = {
                "cjk": cjk_count(rest),
                "figures": record["raw"].count('<img class="zoomable"'),
                "tables": sum(1 for ln in record["raw"].splitlines() if "|" in ln and TABLE_RE.match(ln)),
            }
            context = ('<div class="section-context"><a class="section-back" href="../">'
                       '<span aria-hidden="true">←</span> %s目录</a><span>%s　%s</span></div>'
                       % (html.escape(record["chapter_label"]), html.escape(record["chapter_label"]),
                          html.escape(record["chapter_zh"])))
            body = "\n\n".join([context, heading, page_meta(counts), rest])
            body = body.replace('src="../../images/', 'src="../../../images/')
            # 第 9 章有 18 张图写在有序列表项里，保留了 Markdown 图片语法。
            body = body.replace("](../images/", "](../../images/")
            md = "---\ntitle: %s\n---\n\n%s%s" % (
                json.dumps(heading_plain(record["title"]), ensure_ascii=False),
                body,
                pager_html(record, previous, following),
            )
            path = CHAPTERS_DIR / record["chapter_slug"] / (record["slug"] + ".md")
        path.write_text(md + "\n", encoding="utf-8")
    return info


def build_volume_cards(book):
    cards = []
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        items = "<br>".join("%s　%s" % (chapter_label(c), html.escape(c["zh"])) for c in chapters)
        cards.append(
            '<a class="vol-card" href="chapters/%s/">'
            '<div class="vol-no">%s</div><div class="vol-title">%s</div>'
            '<div class="vol-en">%s</div><div class="vol-chap">%s</div></a>'
            % (chapter_slug(chapters[0]), vol["no"], html.escape(vol["zh"]), html.escape(vol["en"]), items)
        )
    return "\n".join(cards)


def build_stats(book, info):
    total = sum(v["stats"]["cjk"] for v in info.values())
    figs = sum(v["stats"]["figures"] for v in info.values())
    tables = sum(v["stats"]["tables"] for v in info.values())
    secs = sum(1 for v in info.values() for s in v["sections"] if s["level"] == 2 and SEC_RE.match(s["text"]))
    chapters = sum(1 for c in book["chapters"] if chapter_kind(c) != "appendix")
    return (
        "<span><b>%d</b> 章</span><span><b>%d</b> 卷</span><span><b>%d</b> 节</span>"
        "<span><b>%.1f</b> 万字</span><span><b>%d</b> 幅插图</span><span><b>%d</b> 张表格</span>"
        % (chapters, len(book["volumes"]), secs, total / 10000, figs, tables)
    )


def update_region(text, start, end, payload):
    if start not in text or end not in text:
        return text
    pre, rest = text.split(start, 1)
    _, post = rest.split(end, 1)
    return pre + start + "\n" + payload + "\n" + end + post


def build_contents(book, info):
    prefix = "../"
    chunks = []
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        chunks.append('<div class="toc-vol">')
        chunks.append('<h2 id="vol-%d">%s　%s</h2>' % (vi + 1, vol["no"], html.escape(vol["zh"])))
        chunks.append('<p class="toc-vol-en">Volume %d · %s</p>' % (vi + 1, html.escape(vol["en"])))
        for ch in chapters:
            slug = chapter_slug(ch)
            chunks.append(
                '<a class="toc-ch" href="%schapters/%s/">'
                '<span class="toc-ch-no">%s</span><span class="toc-ch-title">%s</span>'
                '<span class="toc-ch-en">%s</span></a>'
                % (prefix, slug, chapter_label(ch), html.escape(ch["zh"]), html.escape(ch["en"]))
            )
            secs = [s for s in info[ch["num"]]["sections"] if s["level"] == 2 and SEC_RE.match(s["text"])]
            if secs:
                chunks.append('<div class="toc-secs">')
                for s in secs:
                    page = info[ch["num"]]["section_pages"].get(s["anchor"])
                    if page:
                        href = "%schapters/%s/%s/" % (prefix, slug, page["slug"])
                    else:
                        href = "%schapters/%s/#%s" % (prefix, slug, s["anchor"])
                    chunks.append('<a href="%s">%s</a>' % (href, html.escape(heading_plain(s["text"]))))
                chunks.append("</div>")
        chunks.append("</div>")
    return "\n".join(chunks)


def build_glossary(book):
    src = DATA / "glossary.tsv"
    rows = []
    if src.exists():
        for line in src.read_text(encoding="utf-8").splitlines()[1:]:
            cells = line.split("\t")
            if len(cells) >= 4:
                rows.append((cells[0], cells[1], cells[2], cells[3]))
    vol_of = {c["num"]: c["vol"] for c in book["chapters"]}
    groups = {}
    for en, zh, note, ch in rows:
        try:
            vol = vol_of.get(int(ch), 0)
        except ValueError:
            vol = 0
        groups.setdefault(vol, []).append((en, zh, note, ch))

    blocks = [
        "---",
        "title: 术语表",
        "hide:",
        "  - toc",
        "---",
        "",
        "# 术语表",
        "",
        '<p class="page-lead">全书术语按卷汇集，卷内按英文条目排序；「章」列为该词首次出现的章节，'
        "说明中的「—」表示暂无单独释义。</p>",
        "",
    ]
    for vi, vol in enumerate(book["volumes"]):
        entries = groups.get(vi)
        if not entries:
            continue
        blocks.append('<h2 id="g-vol-%d">%s　%s</h2>' % (vi + 1, vol["no"], html.escape(vol["zh"])))
        blocks.append("")
        blocks.append("| English | 中文 | 说明 | 章 |")
        blocks.append("|---|---|---|---|")
        for en, zh, note, ch in sorted(entries, key=lambda r: r[0].lower()):
            blocks.append("| %s | %s | %s | %s |" % (en, zh, note or "—", ch))
        blocks.append("")
    return "\n".join(blocks)


def sync_images():
    if not IMAGES_SRC.exists():
        return
    if IMAGES_OUT.exists():
        shutil.rmtree(IMAGES_OUT)
    shutil.copytree(IMAGES_SRC, IMAGES_OUT)


def sync_nav(book, info):
    """把 nav 与 extra.booknav 写进 mkdocs.yml 的标记区间。"""
    path = ROOT / "mkdocs.yml"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    nav = ["nav:"]
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        nav.append("  - %s　%s:" % (vol["no"], vol["zh"]))
        for c in chapters:
            nav.append("      - %s　%s:" % (chapter_label(c), c["zh"]))
            slug = chapter_slug(c)
            nav.append("          - %s: chapters/%s/index.md" % (json.dumps("章首与导读", ensure_ascii=False), slug))
            for page in info[c["num"]]["pages"]:
                nav.append("          - %s: chapters/%s/%s.md"
                           % (json.dumps(heading_plain(page["title"]), ensure_ascii=False), slug, page["slug"]))
    nav.append("  - 读本资料:")
    nav.append("      - 术语表: glossary.md")
    nav.append("      - 全书校核记录: audit.md")
    nav.append("      - 关于本书: about.md")

    booknav = ["  booknav:"]
    booknav.append("    - text: 首页")
    booknav.append("      link: .")
    booknav.append("    - text: 目录")
    booknav.append("      link: contents/")
    booknav.append("    - text: 卷")
    booknav.append("      children:")
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        booknav.append("        - text: %s　%s" % (vol["no"], vol["zh"]))
        booknav.append("          link: chapters/%s/" % chapter_slug(chapters[0]))
    booknav.append("    - text: 读本资料")
    booknav.append("      children:")
    booknav.append("        - text: 术语表")
    booknav.append("          link: glossary/")
    booknav.append("        - text: 全书校核记录")
    booknav.append("          link: audit/")
    booknav.append("        - text: 关于本书")
    booknav.append("          link: about/")

    text = update_region(text, "# NAV:START", "# NAV:END", "\n".join(nav))
    text = update_region(text, "# BOOKNAV:START", "# BOOKNAV:END", "\n".join(booknav))
    path.write_text(text, encoding="utf-8")


def main():
    book = load_book()
    info = write_chapters(book)
    contents = "---\ntitle: 完整目录\nhide:\n  - toc\n---\n\n" + build_contents(book, info)
    (DOCS / "contents.md").write_text(contents + "\n", encoding="utf-8")
    (DOCS / "glossary.md").write_text(build_glossary(book) + "\n", encoding="utf-8")
    index = DOCS / "index.md"
    if index.exists():
        text = index.read_text(encoding="utf-8")
        text = update_region(text, "<!-- VOLUMES:START -->", "<!-- VOLUMES:END -->", build_volume_cards(book))
        text = update_region(text, "<!-- STATS:START -->", "<!-- STATS:END -->", build_stats(book, info))
        index.write_text(text, encoding="utf-8")
    sync_images()
    sync_nav(book, info)
    page_count = sum(len(v["pages"]) + 1 for v in info.values())
    print("已生成 %d 个章首页和 %d 个小节/习题/章末页，同步目录、术语表与导航。" % (len(book["chapters"]), page_count - len(book["chapters"])))


if __name__ == "__main__":
    main()
    from link_internal_refs import link_internal_refs
    link_internal_refs()
