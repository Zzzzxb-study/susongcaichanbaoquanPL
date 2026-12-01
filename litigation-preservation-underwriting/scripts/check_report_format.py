#!/usr/bin/env python3
"""Report format checker for litigation-preservation underwriting reports.

Enforces the rules in references/report-format-spec.md against a rendered HTML
report: naming/version, section skeleton, conclusion vocabulary, tag CSS safety,
column widths for tag columns, empty cells, leftover placeholders and markdown
asterisks, and print media rules.

Exit code 0 = pass, 1 = problems found, 2 = cannot check (bad input).
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
from pathlib import Path
from typing import Any

VERSION_PATTERN = re.compile(r"-诉责险审核报告-v(\d{3})\.html$", re.IGNORECASE)
CONCLUSION_WHITELIST = (
    "超出产品边界",
    "存在重大风险",
    "证据不足，待补件",
    "需专项复核",
    "风险需缓释",
    "暂未发现重大风险",
)
REQUIRED_SECTIONS = (
    ("一", ("核心结论",)),
    ("二", ("案件概要",)),
    ("三", ("后续核查", "处理建议", "缓释")),
    ("四", ("关键风险", "风险发现")),
    ("五", ("主要依据", "证据")),
)
TAG_COLUMN_MIN_WIDTH = 146
NUMERAL_SEQUENCE = "一二三四五六七八九十"

STYLE_BLOCK = re.compile(r"<style[^>]*>(.*?)</style>", re.S | re.I)
TABLE_BLOCK = re.compile(r"<table([^>]*)>(.*?)</table>", re.S | re.I)
COLGROUP_BLOCK = re.compile(r"<colgroup[^>]*>(.*?)</colgroup>", re.S | re.I)
COL_BLOCK = re.compile(r"<col[^>]*>", re.I)
ROW_BLOCK = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
CELL_BLOCK = re.compile(r"<(td|th)([^>]*)>(.*?)</\1>", re.S | re.I)
H2_BLOCK = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S | re.I)
DECISION_BLOCK = re.compile(r'<div[^>]*class="[^"]*\bdecision\b[^"]*"[^>]*>(.*?)</div>', re.S | re.I)
TAG_SPAN = re.compile(r'<span[^>]*class="[^"]*\btag\b', re.I)
SCRIPT_BLOCK = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
ANY_TAG = re.compile(r"<[^>]+>")


def strip_tags(value: str) -> str:
    """Return visible text of a fragment."""
    return html_lib.unescape(ANY_TAG.sub("", value)).strip()


def style_text(document: str) -> str:
    """Concatenate all style blocks, lowercased and stripped of comments."""
    joined = " ".join(m.group(1) for m in STYLE_BLOCK.finditer(document))
    return re.sub(r"/\*.*?\*/", " ", joined, flags=re.S).lower()


def css_rule_body(style: str, selector: str) -> list[str]:
    """Return declaration bodies of rules whose selector list contains selector."""
    bodies: list[str] = []
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", style):
        selectors = match.group(1)
        if re.search(rf"(^|,)\s*{re.escape(selector)}\s*(,|$)", selectors):
            bodies.append(match.group(2))
    return bodies


def check_tag_css(style: str, problems: list[dict[str, Any]]) -> None:
    """Tags must never be nowrap and must be allowed to shrink inside a cell."""
    bodies = css_rule_body(style, ".tag")
    if not bodies:
        problems.append(
            {"level": "error", "rule": "tag-css-missing", "message": "样式表缺少 .tag 规则，无法保证标签不溢出"}
        )
        return
    joined = " ".join(bodies)
    if "nowrap" in joined:
        problems.append(
            {
                "level": "error",
                "rule": "tag-nowrap",
                "message": ".tag 使用了 nowrap：固定列宽表格里会溢出压住右侧正文，必须改为正常换行",
            }
        )
    if "max-width" not in joined:
        problems.append(
            {
                "level": "warn",
                "rule": "tag-max-width",
                "message": ".tag 缺少 max-width，标签仍可能在窄列中溢出",
            }
        )
    if "white-space" not in joined and "nowrap" not in joined:
        problems.append(
            {
                "level": "warn",
                "rule": "tag-white-space",
                "message": ".tag 未显式声明 white-space: normal，继承风险未知",
            }
        )


def check_num_css(style: str, problems: list[dict[str, Any]]) -> None:
    """Numbering columns must not break in the middle (F-001)."""
    bodies = css_rule_body(style, "td.num")
    if not bodies or "nowrap" not in " ".join(bodies):
        problems.append(
            {
                "level": "warn",
                "rule": "num-wrap",
                "message": "td.num 未设置 white-space: nowrap，编号可能被拆成两行（F- / 001）",
            }
        )


def check_print_css(style: str, problems: list[dict[str, Any]]) -> None:
    """A print block must exist so the PDF keeps table headers and page rules."""
    if "@media print" not in style:
        problems.append(
            {"level": "error", "rule": "print-media", "message": "缺少 @media print 块，PDF 版式不受控"}
        )
        return
    print_part = style[style.index("@media print") :]
    if "table-header-group" not in print_part:
        problems.append(
            {
                "level": "warn",
                "rule": "print-thead",
                "message": "@media print 未设置 thead 重复，跨页表格会丢表头",
            }
        )


def parse_tables(document: str) -> list[dict[str, Any]]:
    """Extract table structure: class, column widths, rows of cells."""
    tables: list[dict[str, Any]] = []
    for match in TABLE_BLOCK.finditer(document):
        attrs, inner = match.group(1), match.group(2)
        widths: list[str] = []
        colgroup = COLGROUP_BLOCK.search(inner)
        if colgroup:
            for col in COL_BLOCK.finditer(colgroup.group(1)):
                style_attr = re.search(r'style="([^"]*)"', col.group(0), re.I)
                width = ""
                if style_attr:
                    found = re.search(r"width\s*:\s*([^;\"']+)", style_attr.group(1), re.I)
                    if found:
                        width = found.group(1).strip()
                widths.append(width)
        rows: list[dict[str, Any]] = []
        for row in ROW_BLOCK.finditer(inner):
            cells: list[dict[str, Any]] = []
            for cell in CELL_BLOCK.finditer(row.group(1)):
                cell_attrs, cell_inner = cell.group(2), cell.group(3)
                class_match = re.search(r'class="([^"]*)"', cell_attrs)
                span_match = re.search(r'colspan="(\d+)"', cell_attrs, re.I)
                cells.append(
                    {
                        "kind": cell.group(1).lower(),
                        "class": class_match.group(1) if class_match else "",
                        "html": cell_inner,
                        "text": strip_tags(cell_inner),
                        "has_tag": bool(TAG_SPAN.search(cell_inner)),
                        "colspan": int(span_match.group(1)) if span_match else 1,
                    }
                )
            rows.append({"cells": cells})
        class_attr = (re.search(r'class="([^"]*)"', attrs) or None)
        tables.append(
            {
                "class": class_attr.group(1) if class_attr else "",
                "widths": widths,
                "rows": rows,
            }
        )
    return tables


def check_tables(tables: list[dict[str, Any]], problems: list[dict[str, Any]]) -> None:
    """Check empty cells and tag-column widths."""
    for index, table in enumerate(tables, start=1):
        body_rows = [
            row for row in table["rows"] if row["cells"] and all(c["kind"] == "td" for c in row["cells"])
        ]
        for row_no, row in enumerate(body_rows, start=1):
            for cell_no, cell in enumerate(row["cells"], start=1):
                if not cell["text"] and not cell["has_tag"]:
                    problems.append(
                        {
                            "level": "error",
                            "rule": "empty-cell",
                            "message": f"第 {index} 张表第 {row_no} 行第 {cell_no} 列为空单元格，"
                            "不适用请写「不适用」，未取得请写「待核实」",
                        }
                    )
        if any(cell["colspan"] > 1 for row in table["rows"] for cell in row["cells"]):
            continue
        column_count = max((len(row["cells"]) for row in body_rows), default=0)
        for column in range(column_count):
            column_cells = [row["cells"][column] for row in body_rows if len(row["cells"]) > column]
            if len(column_cells) < 2 or not all(cell["has_tag"] for cell in column_cells):
                continue
            if column >= len(table["widths"]):
                continue
            raw = table["widths"][column]
            width = int(raw[:-2]) if raw.endswith("px") and raw[:-2].isdigit() else None
            if width is None:
                problems.append(
                    {
                        "level": "warn",
                        "rule": "tag-column-width-unknown",
                        "message": f"第 {index} 张表第 {column + 1} 列承载标签，但 colgroup 未给出像素宽度",
                    }
                )
            elif width < TAG_COLUMN_MIN_WIDTH:
                problems.append(
                    {
                        "level": "error",
                        "rule": "tag-column-narrow",
                        "message": f"第 {index} 张表第 {column + 1} 列承载标签但宽 {width}px"
                        f"（< {TAG_COLUMN_MIN_WIDTH}px），标签会溢出或折行",
                    }
                )


def check_fixed_colgroup(tables: list[dict[str, Any]], style: str, problems: list[dict[str, Any]]) -> None:
    """Fixed layout tables need an explicit colgroup."""
    if "table-layout: fixed" not in style and "table-layout:fixed" not in style:
        return
    for index, table in enumerate(tables, start=1):
        if "fixed" in table["class"] and not table["widths"]:
            problems.append(
                {
                    "level": "warn",
                    "rule": "colgroup-missing",
                    "message": f"第 {index} 张表使用 fixed 布局但缺少 colgroup，列宽不可控",
                }
            )


def check_sections(document: str, problems: list[dict[str, Any]]) -> None:
    """Section skeleton: numbering must be continuous and follow the spec order."""
    headings = [strip_tags(m.group(1)) for m in H2_BLOCK.finditer(document)]
    if len(headings) < len(REQUIRED_SECTIONS):
        problems.append(
            {
                "level": "error",
                "rule": "section-count",
                "message": f"正文节数不足：找到 {len(headings)} 节，规范要求至少 {len(REQUIRED_SECTIONS)} 节",
            }
        )
    for position, (numeral, keywords) in enumerate(REQUIRED_SECTIONS):
        if position >= len(headings):
            break
        heading = headings[position]
        if not heading.startswith(f"{numeral}、"):
            problems.append(
                {
                    "level": "error",
                    "rule": "section-number",
                    "message": f"第 {position + 1} 节标题应为「{numeral}、…」，实际为「{heading}」",
                }
            )
        if not any(keyword in heading for keyword in keywords):
            problems.append(
                {
                    "level": "warn",
                    "rule": "section-title",
                    "message": f"第 {position + 1} 节标题「{heading}」未包含规范关键词 {keywords[0]}",
                }
            )


def check_conclusion(document: str, problems: list[dict[str, Any]]) -> None:
    """Core conclusion must stay inside the six-value whitelist."""
    match = DECISION_BLOCK.search(document)
    if not match:
        problems.append(
            {"level": "error", "rule": "decision-missing", "message": "未找到核心结论区块（div.decision）"}
        )
        return
    conclusion = strip_tags(match.group(1))
    if not any(conclusion.startswith(item) for item in CONCLUSION_WHITELIST):
        problems.append(
            {
                "level": "error",
                "rule": "conclusion-vocabulary",
                "message": f"核心结论「{conclusion}」不在六档白名单内：{ '、'.join(CONCLUSION_WHITELIST) }",
            }
        )


def check_residue(document: str, problems: list[dict[str, Any]]) -> None:
    """Placeholders and Markdown emphasis must not leak into the report."""
    visible = SCRIPT_BLOCK.sub("", document)
    if "{{" in visible:
        problems.append(
            {
                "level": "error",
                "rule": "placeholder-left",
                "message": f"存在 {visible.count('{{')} 处未替换的模板占位符 {{…}}",
            }
        )
    if "**" in visible:
        problems.append(
            {
                "level": "error",
                "rule": "markdown-bold-left",
                "message": f"存在 {visible.count('**') // 2} 处未转换的 Markdown 加粗标记 **，应转为 <strong>",
            }
        )


def check_filename(html_path: Path, metadata: dict[str, Any] | None, problems: list[dict[str, Any]]) -> None:
    """Filename must follow the registered project name and version pattern."""
    name = html_path.name
    match = VERSION_PATTERN.search(name)
    if not match:
        problems.append(
            {
                "level": "error",
                "rule": "filename-pattern",
                "message": f"文件名「{name}」不符合「{{项目名称}}-诉责险审核报告-vNNN.html」",
            }
        )
    if "SZX-" in name:
        problems.append(
            {
                "level": "error",
                "rule": "filename-case-id",
                "message": "文件名含案件号前缀 SZX-，案件 ID 只应出现在正文封面与页脚",
            }
        )
    if not metadata:
        return
    project_name = str(metadata.get("project_name") or "").strip()
    if project_name and not name.startswith(f"{project_name}-诉责险审核报告-"):
        problems.append(
            {
                "level": "error",
                "rule": "filename-project",
                "message": f"文件名未以 case-meta 的 project_name「{project_name}」开头",
            }
        )
    version = match.group(1) if match else ""
    for field, label in (
        ("latest_report_html", "HTML"),
        ("latest_report_markdown", "Markdown"),
        ("latest_report_pdf", "PDF"),
    ):
        registered = str(metadata.get(field) or "")
        if registered and version and f"-v{version}." not in registered:
            problems.append(
                {
                    "level": "warn",
                    "rule": "version-mismatch",
                    "message": f"case-meta 的 {field}（{label}）版本与本次 HTML 的 v{version} 不一致",
                }
            )


def check_report(html_path: Path, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run every check and return a machine-readable result."""
    document = html_path.read_text(encoding="utf-8")
    style = style_text(document)
    problems: list[dict[str, Any]] = []

    check_filename(html_path, metadata, problems)
    check_tag_css(style, problems)
    check_num_css(style, problems)
    check_print_css(style, problems)
    tables = parse_tables(document)
    check_tables(tables, problems)
    check_fixed_colgroup(tables, style, problems)
    check_sections(document, problems)
    check_conclusion(document, problems)
    check_residue(document, problems)

    errors = [item for item in problems if item["level"] == "error"]
    warnings = [item for item in problems if item["level"] == "warn"]
    return {
        "status": "PASS" if not errors else "FAIL",
        "file": str(html_path),
        "tables_checked": len(tables),
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验审核报告版式是否符合输出格式规范")
    parser.add_argument("html_path", type=Path)
    parser.add_argument("--case-meta", type=Path, help="case-meta.json，用于核对文件名与登记版本")
    parser.add_argument("--json", action="store_true", help="输出机器可读结果")
    args = parser.parse_args(argv)

    html_path = args.html_path
    if not html_path.is_file():
        print(f"找不到报告文件：{html_path}")
        return 2

    metadata: dict[str, Any] | None = None
    if args.case_meta:
        if not args.case_meta.is_file():
            print(f"找不到 case-meta：{args.case_meta}")
            return 2
        metadata = json.loads(args.case_meta.read_text(encoding="utf-8"))

    result = check_report(html_path, metadata)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"[{result['status']}] {result['file']}（检查表格 {result['tables_checked']} 张）")
        for item in result["errors"]:
            print(f"  ✗ [{item['rule']}] {item['message']}")
        for item in result["warnings"]:
            print(f"  ! [{item['rule']}] {item['message']}")
        if result["status"] == "PASS":
            print("  版式符合 references/report-format-spec.md")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
