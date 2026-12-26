#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐章校核译文结构、例题、图表、肖像与习题数量。

基线来自原书第 8 版：data/structure.json 是节/小节/例题/图/表计数，
data/numbered_figures.json 是 301 张带编号插图，data/unnumbered_figures.json
是 175 张无编号插图，data/portraits.json 是 82 张人物肖像，
data/exercise_counts.json 是由原书逐节核对后固化的题号计数。

运行：python scripts/check_content.py
通过时会写出 docs/audit.md。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

# 行首的题号允许原书难度星号被译为 Markdown/LaTeX 形式。
ITEM_RE = re.compile(r"^(?:[$\\*∗]|ast)*(\d+)\.(?:\s|$)")
EXERCISE_MARKER_RE = re.compile(
    r"<!--\s*图形题号[:：]\s*([0-9]+(?:\s*[–—−-]\s*[0-9]+)?"
    r"(?:\s*[,，]\s*[0-9]+(?:\s*[–—−-]\s*[0-9]+)?)*)\s*-->"
)
EXAMPLE_RE = re.compile(r"\*\*例\s*(\d+)\*\*")
TABLE_CAPTION_RE = re.compile(r"(?m)^\*表\s*\d+")
MD_TABLE_RULE_RE = re.compile(r"^[ \t]*\|?[\s:|-]*-{3,}[\s:|-]*$")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
H2_RE = re.compile(r"(?m)^## (.+?)\s*$")


def load_json(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def blocks(text):
    """返回 [(二级标题, 该标题后的正文)]。"""
    matches = list(H2_RE.finditer(text))
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append((m.group(1).strip(), text[m.end():end]))
    return out


def item_numbers(body):
    nums = [int(m.group(1)) for line in body.splitlines()
            if (m := ITEM_RE.match(line))]
    # 纯图形题组的题号保留在裁图中，以隐藏标记补充校核用的题号。
    for group in EXERCISE_MARKER_RE.findall(body):
        for token in re.split(r"[,，]", group):
            m = re.fullmatch(r"\s*(\d+)\s*(?:[–—−-]\s*(\d+))?\s*", token)
            if m:
                a = int(m.group(1))
                b = int(m.group(2)) if m.group(2) else a
                nums.extend(range(a, b + 1))
    return sorted(nums)


def cjk_count(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def main():
    errors = []
    def bad(message):
        errors.append(message)

    book = yaml.safe_load((ROOT / "book.yml").read_text(encoding="utf-8"))
    chapters = book.get("chapters", [])
    volumes = book.get("volumes", [])
    if [c.get("num") for c in chapters] != list(range(1, 14)):
        bad("book.yml：应恰有第 1–13 章且顺序连续")
    if len(volumes) != 5:
        bad(f"book.yml：卷数应为 5，实际 {len(volumes)}")
    if "no" not in volumes[0] if volumes else False:
        bad("book.yml：卷键名 no 被 YAML 解析成了布尔值，请保留引号")

    structure = load_json("structure.json")["chapters"]
    numbered = load_json("numbered_figures.json")["figures"]
    unnumbered = load_json("unnumbered_figures.json")["figures"]
    portraits = load_json("portraits.json")["portraits"]
    expected_items = load_json("exercise_counts.json")["chapters"]

    if len(numbered) != 301:
        bad(f"编号图清单应为 301 张，实际 {len(numbered)}")
    if len(unnumbered) != 175:
        bad(f"无编号图清单应为 175 张，实际 {len(unnumbered)}")
    if len(portraits) != 82:
        bad(f"肖像清单应为 82 张，实际 {len(portraits)}")

    numbered_ids = {v["id"]: v for v in numbered}
    unnumbered_ids = {v["id"]: v for v in unnumbered}
    portrait_ids = {v["id"]: v for v in portraits}
    all_catalogued = set(numbered_ids) | set(unnumbered_ids) | set(portrait_ids)

    end_names = {
        "review": ("复习题",),
        "supplementary": ("补充练习", "补充习题"),
        "computer_projects": ("计算机项目",),
        "explorations": ("计算与探索", "计算与探究"),
        "writing_projects": ("写作项目",),
    }

    audit_rows = []
    totals = Counter()
    referenced_files = set()

    for ch in chapters:
        ci = ch["num"]
        src = ROOT / ch["src"]
        if not src.exists():
            bad(f"第 {ci} 章源文件不存在：{ch['src']}")
            continue
        text = src.read_text(encoding="utf-8")
        bb = structure[str(ci)]

        heads = H2_RE.findall(text)
        numbered_heads = [m.group(1) for h in heads
                          if (m := re.match(r"^(\d+\.\d+)\s", h))]
        section_heads = [s["no"] for s in bb["sections"]]
        if numbered_heads != section_heads:
            bad(f"第 {ci} 章：编号节标题与基线不一致；actual={numbered_heads}")

        exercise_heads = [m.group(1) for h in heads
                          if (m := re.match(r"^习题 (\d+\.\d+)$", h))]
        if exercise_heads != section_heads:
            bad(f"第 {ci} 章：习题标题应逐一伴随 72/13 节次；actual={exercise_heads}")

        # 编号小标题（H3）
        subs_actual = re.findall(r"(?m)^### (\d+\.\d+\.\d+)\b", text)
        subs_expected = sorted(bb["subsections"], key=lambda x: tuple(map(int, x.split("."))))
        if subs_actual != subs_expected:
            bad(f"第 {ci} 章：编号小节不符；缺少={sorted(set(subs_expected)-set(subs_actual))} "
                f"多出={sorted(set(subs_actual)-set(subs_expected))}")

        # 章首 H1 与围栏
        h1 = re.findall(r"(?m)^# (.+)$", text)
        if len(h1) != 1 or not re.match(rf"^第 {ci} 章　", h1[0] if h1 else ""):
            bad(f"第 {ci} 章：H1 标题数量或格式不符")
        fences = len(re.findall(r"(?m)^\s*(?:```|~~~)", text))
        if fences % 2:
            bad(f"第 {ci} 章：围栏代码块数量为奇数（{fences}）")
        if "{{FIG:" in text:
            bad(f"第 {ci} 章：仍有未处理的 FIG 占位符")
        if re.search(r"(?m)^(?:EXAMPLE|Solution|Exercises|FIGURE|TABLE)\b", text):
            bad(f"第 {ci} 章：残留未翻译的英文块级标签")

        # 例题：每节编号应从 1 连续；全书合计与基线一致。
        section_blocks = [(title, body) for title, body in blocks(text)
                          if re.match(r"^\d+\.\d+\s", title)]
        per_section_examples = {}
        example_total = 0
        for title, body in section_blocks:
            nums = [int(x) for x in EXAMPLE_RE.findall(body)]
            per_section_examples[title] = len(nums)
            example_total += len(nums)
            if nums and nums != list(range(1, len(nums) + 1)):
                bad(f"第 {ci} 章 {title.split()[0]}：例题编号不连续/有重复 {nums}")
        if example_total != bb["examples"]:
            bad(f"第 {ci} 章：例题 {example_total} != 基线 {bb['examples']}")

        table_caps = len(TABLE_CAPTION_RE.findall(text))
        if table_caps != bb["tables"]:
            bad(f"第 {ci} 章：表题 {table_caps} != 基线 {bb['tables']}")
        md_tables = sum(1 for line in text.splitlines()
                        if "|" in line and MD_TABLE_RULE_RE.match(line))

        # 题号与每节固化计数完全一致（1..N，无缺号、无重号）。
        ex_blocks = {title[3:]: body for title, body in blocks(text)
                     if re.match(r"^习题 \d+\.\d+$", title)}
        sec_counts = expected_items[str(ci)]["sections"]
        for sec_no, expected in sec_counts.items():
            nums = item_numbers(ex_blocks.get(sec_no, ""))
            if nums != list(range(1, expected + 1)):
                bad(f"第 {ci} 章 习题 {sec_no}：题号异常（应有 1–{expected}，实有 {len(nums)} 个）")

        # 章末固定六类条目（关键术语/结论 + 五个习题板块）。
        end_blocks = {title: body for title, body in blocks(text)
                      if not re.match(r"^\d+\.\d+\s", title)
                      and not re.match(r"^习题 \d+\.\d+$", title)}
        key_terms = [h for h in end_blocks if re.match(r"^关键术语[和与]", h)]
        if len(key_terms) != 1:
            bad(f"第 {ci} 章：关键术语和结论/结果标题应恰有 1 个，实际 {key_terms}")
        for key, names in end_names.items():
            hits = [(name, end_blocks[name]) for name in names if name in end_blocks]
            if len(hits) != 1:
                bad(f"第 {ci} 章：章末 {key} 标题应恰有 1 个，实际 {[h[0] for h in hits]}")
            else:
                expected = expected_items[str(ci)]["end"].get(key)
                nums = item_numbers(hits[0][1])
                if expected is None or nums != list(range(1, expected + 1)):
                    bad(f"第 {ci} 章 {hits[0][0]}：题号异常（基线 {expected}，实有 {len(nums)} 个）")

        # 图像：每张恰好引用一次；类别与所属章一致；文件存在。
        refs = IMAGE_RE.findall(text)
        cat = Counter()
        ref_ids = Counter()
        for ref in refs:
            # 有序列表项内的图片由 MkDocs 直接处理，路径相对 docs/chapters；
            # 规范化后再与清单中的 images/chNN/... 路径比较。
            while ref.startswith("../"):
                ref = ref[3:]
            if ref.startswith("/") or ref.startswith("http") or not ref.startswith(f"images/ch{ci:02d}/"):
                bad(f"第 {ci} 章：非本章相对图像引用 {ref}")
                continue
            if not (ROOT / ref).is_file():
                bad(f"第 {ci} 章：图像不存在 {ref}")
            stem = ref.rsplit("/", 1)[-1][:-4]
            if stem in numbered_ids:
                if numbered_ids[stem]["chapter"] != ci:
                    bad(f"第 {ci} 章：引用了别章编号图 {stem}")
                cat["numbered"] += 1
            elif stem in unnumbered_ids:
                if unnumbered_ids[stem]["chapter"] != ci:
                    bad(f"第 {ci} 章：引用了别章无编号图 {stem}")
                cat["unnumbered"] += 1
            elif stem in portrait_ids:
                if portrait_ids[stem]["chapter"] != ci:
                    bad(f"第 {ci} 章：引用了别章肖像 {stem}")
                cat["portraits"] += 1
            else:
                bad(f"第 {ci} 章：清单外图像 {ref}")
            ref_ids[stem] += 1
            referenced_files.add(ref)
        for stem, n in ref_ids.items():
            if n != 1:
                bad(f"第 {ci} 章：图像 {stem} 被引用 {n} 次")

        exp_num = sum(1 for v in numbered if v["chapter"] == ci)
        exp_un = sum(1 for v in unnumbered if v["chapter"] == ci)
        exp_ph = sum(1 for v in portraits if v["chapter"] == ci)
        for label, got, expected in [
            ("编号图", cat["numbered"], exp_num),
            ("无编号图", cat["unnumbered"], exp_un),
            ("肖像", cat["portraits"], exp_ph),
        ]:
            if got != expected:
                bad(f"第 {ci} 章：{label}引用 {got} != 清单 {expected}")

        # 与正文中形如图片但不在清单中的非标准图片行。
        for line in text.splitlines():
            if line.lstrip().startswith("![") and "](images/" not in line:
                bad(f"第 {ci} 章：坏图片行 {line[:80]}")

        cjk = cjk_count(text)
        end_total = sum(expected_items[str(ci)]["end"].values())
        sec_total = sum(expected_items[str(ci)]["sections"].values())
        row = {
            "chapter": ci,
            "title": ch["zh"],
            "sections": len(bb["sections"]),
            "subsections": len(bb["subsections"]),
            "examples": example_total,
            "numbered": cat["numbered"],
            "unnumbered": cat["unnumbered"],
            "portraits": cat["portraits"],
            "tables": table_caps,
            "md_tables": md_tables,
            "sec_exercises": sec_total,
            "end_exercises": end_total,
            "cjk": cjk,
        }
        audit_rows.append(row)
        totals.update(row)

    # 全量文件：既不能缺，也不能留下没有引用的孤儿图像。
    on_disk = {str(p.relative_to(ROOT)) for p in (ROOT / "images").glob("ch*/*.png")}
    expected_files = {str(Path(v["file"])) for v in numbered + unnumbered + portraits}
    if on_disk != expected_files:
        bad(f"images/ 与清单不一致：缺少 {sorted(expected_files-on_disk)[:5]}，"
            f"多出 {sorted(on_disk-expected_files)[:5]}")
    if referenced_files != expected_files:
        bad(f"正文图像引用不是清单的精确集合：未引用 {sorted(expected_files-referenced_files)[:5]}")

    # 术语表。
    glossary = (DATA / "glossary.tsv").read_text(encoding="utf-8").splitlines()
    term_rows = [line for line in glossary[1:] if line.strip()]
    if len(term_rows) != 297:
        bad(f"术语表应为 297 条，实际 {len(term_rows)}")
    for i, line in enumerate(glossary[1:], 2):
        if line.strip() and len(line.split("\t")) < 4:
            bad(f"glossary.tsv 第 {i} 行不足四列")

    # 基线数量的大数闸门。
    expected_totals = {
        "sections": 72,
        "subsections": 364,
        "examples": 884,
        "tables": 82,
        "md_tables": 118,
        "numbered": 301,
        "unnumbered": 175,
        "portraits": 82,
        "sec_exercises": 3533,
        "end_exercises": 1297,
    }
    for key, want in expected_totals.items():
        if totals[key] != want:
            bad(f"全书 {key} 合计 {totals[key]} != {want}")
    if totals["sec_exercises"] + totals["end_exercises"] != 4830:
        bad("全书编号习题合计应为 4830")

    if errors:
        print("内容校核失败：", file=sys.stderr)
        for e in errors[:80]:
            print(" -", e, file=sys.stderr)
        if len(errors) > 80:
            print(f" … 共 {len(errors)} 条", file=sys.stderr)
        return 1

    # 写成站点上的公开校核页（每次检查重新生成）。
    lines = [
        "---",
        "title: 全书校核记录",
        "hide:",
        "  - toc",
        "---",
        "",
        "# 全书校核记录",
        "",
        '<p class="page-lead">这份记录由 <code>scripts/check_content.py</code> 自动生成。'
        "它对照原书第 8 版的印刷页基线，逐章核对编号节、小节、例题、图、表、人物肖像与题号。"
        "原书前言、附录、答案与索引不在本译本范围内。</p>",
        "",
        "## 核验结果",
        "",
        f"- 正文 **{len(chapters)} 章**，按主题分为 **{len(volumes)} 卷**；共有 **{totals['sections']} 个编号节**、**{totals['subsections']} 个编号小节**。",
        f"- **{totals['examples']} 个编号例题**；全书共 **{totals['md_tables']} 个 Markdown 表格**，其中 **{totals['tables']} 张带编号表题**。例题与表题均保留原书编号。",
        f"- **{totals['numbered']} 张带编号插图**、**{totals['unnumbered']} 张无编号插图**、**{totals['portraits']} 张人物肖像**，共 **{len(expected_files)} 个图像文件**。正文引用与清单逐项一致，图像文件无缺漏、无未引用孤儿。",
        f"- **{totals['sec_exercises']} 道分节习题 + {totals['end_exercises']} 道章末条目 = {totals['sec_exercises']+totals['end_exercises']} 个编号习题/项目**。逐节题号从 1 连续到 N，无缺号、无重号；复习题、补充习题、计算机项目、计算与探索/探究、写作项目以及关键术语板块均已保留。",
        f"- 全书正文 **{totals['cjk']:,} 个汉字**（不含公式、代码、英文术语与图像文字）；术语表 **{len(term_rows)} 条**。",
        "- 全稿没有未处理的 `{{FIG:…}}` 占位符、未配平的代码围栏或清单之外的图片；图片引用逐项落到 `images/`。",
        "- 习题计数基线见 `data/exercise_counts.json`；编号图、无编号图与肖像分别在 `data/numbered_figures.json`、`data/unnumbered_figures.json`、`data/portraits.json`。",
        "",
        "## 逐章清单",
        "",
        "| 章 | 编号节 | 小节 | 编号例题 | 编号图 | 无编号图 | 肖像 | 编号表 | Markdown 表格 | 分节习题 | 章末条目 | 正文汉字 |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in audit_rows:
        lines.append(
            f"| {r['chapter']} | {r['sections']} | {r['subsections']} | {r['examples']} | "
            f"{r['numbered']} | {r['unnumbered']} | {r['portraits']} | {r['tables']} | {r['md_tables']} | "
            f"{r['sec_exercises']} | {r['end_exercises']} | {r['cjk']:,} |"
        )
    lines.append(
        f"| **合计** | **{totals['sections']}** | **{totals['subsections']}** | **{totals['examples']}** | "
        f"**{totals['numbered']}** | **{totals['unnumbered']}** | **{totals['portraits']}** | **{totals['tables']}** | **{totals['md_tables']}** | "
        f"**{totals['sec_exercises']}** | **{totals['end_exercises']}** | **{totals['cjk']:,}** |"
    )
    lines += [
        "",
        "## 检查方法",
        "",
        "1. 从原书第 8 版的目录、印刷页与图题补齐结构基线；`structure.json` 保存每节的 PDF/印刷页区间。",
        "2. 逐个二级标题核对 72 组编号节与 72 组习题标题，逐个编号三级标题核对 364 个小节。",
        "3. 逐节读取题号，要求每节与章末各板块均为 1–N 的连续序列；`exercise_counts.json` 的每个 N 都在抽译前/校订后与原书印刷页对照。",
        "4. 图清单由原书 301 个 FIGURE 图题、82 张人物肖像及 175 张习题/正文无编号插图组成。逐个比对正文引用、所属章与磁盘文件。",
        "5. 例题号按节检查 1–N 连续，表题按章检查总数；再运行 `scripts/build_site.py`、`mkdocs build --strict` 与 `scripts/check_links.py` 检查站点构建、链接和锚点。",
        "",
        "> 译文仅供学习交流；原书文字、插图与商标的权利归原作者与出版方所有。",
        "",
    ]
    (DOCS / "audit.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"内容校核通过：{len(chapters)} 章 / {totals['sections']} 节 / "
          f"{totals['subsections']} 小节 / {totals['examples']} 例题 / "
          f"{totals['numbered']} 编号图 + {totals['unnumbered']} 无编号图 + "
          f"{totals['portraits']} 肖像 / {totals['tables']} 表 / "
          f"{totals['sec_exercises'] + totals['end_exercises']} 习题条目")
    print(f"已写 docs/audit.md；正文汉字 {totals['cjk']:,}，术语表 {len(term_rows)} 条。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
