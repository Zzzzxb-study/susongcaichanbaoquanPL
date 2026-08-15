#!/usr/bin/env python3
"""Build a workflow-friendly Markdown reference from the SPC causes-of-action page."""

from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path


L1_RE = re.compile(r"^\u7b2c[\u4e00-\u9fff]+\u90e8\u5206\s+")
L2_RE = re.compile(r"^[\u4e00-\u9fff]+\u3001")
L3_RE = re.compile(r"^(\d+)\.")
L4_RE = re.compile(r"^\uff08(\d+)\uff09")
EXPECTED = {"l1": 12, "l2": 59, "l3": 514, "l4": 470}

SCOPE = {
    1: ("general_contentious", "一般争讼"),
    2: ("general_contentious", "一般争讼"),
    3: ("general_contentious", "一般争讼"),
    4: ("general_contentious", "一般争讼"),
    5: ("general_contentious", "一般争讼"),
    6: ("general_contentious", "一般争讼"),
    7: ("general_contentious", "一般争讼"),
    8: ("general_contentious", "一般争讼"),
    9: ("general_contentious", "一般争讼"),
    10: ("general_contentious", "一般争讼"),
    11: ("noncontentious", "非讼程序"),
    12: ("special_litigation", "特殊诉讼"),
}


def classify(line: str) -> str | None:
    if L1_RE.match(line):
        return "l1"
    if L2_RE.match(line):
        return "l2"
    if L3_RE.match(line):
        return "l3"
    if L4_RE.match(line):
        return "l4"
    return None


def locate_official_list(lines: list[str]) -> list[str]:
    starts = [i for i, line in enumerate(lines) if L1_RE.match(line.strip())]
    for start in reversed(starts):
        items = [line.strip() for line in lines[start:] if line.strip()]
        counts = Counter(filter(None, (classify(item) for item in items)))
        if all(counts[key] == value for key, value in EXPECTED.items()):
            unknown = [item for item in items if classify(item) is None]
            if unknown:
                raise ValueError(f"Unrecognized lines in official list: {unknown[:3]}")
            return items
    raise ValueError("Could not locate the complete 2025-revision official list")


def build_markdown(items: list[str], source_url: str) -> str:
    sections: list[dict] = []
    current_section: dict | None = None
    current_l2: dict | None = None
    current_l3: dict | None = None

    for item in items:
        level = classify(item)
        if level == "l1":
            index = len(sections) + 1
            scope_code, scope_name = SCOPE[index]
            current_section = {
                "index": index,
                "title": item,
                "scope_code": scope_code,
                "scope_name": scope_name,
                "groups": [],
            }
            sections.append(current_section)
            current_l2 = None
            current_l3 = None
        elif level == "l2":
            if current_section is None:
                raise ValueError("Second-level item appears before a first-level item")
            current_l2 = {"title": item, "items": []}
            current_section["groups"].append(current_l2)
            current_l3 = None
        elif level == "l3":
            if current_l2 is None:
                raise ValueError("Third-level item appears before a second-level item")
            match = L3_RE.match(item)
            current_l3 = {
                "number": int(match.group(1)),
                "title": item,
                "children": [],
            }
            current_l2["items"].append(current_l3)
        elif level == "l4":
            if current_l3 is None:
                raise ValueError("Fourth-level item appears before a third-level item")
            match = L4_RE.match(item)
            current_l3["children"].append(
                {"number": int(match.group(1)), "title": item}
            )

    lines = [
        "---",
        'title: "一般民事诉讼案由清单（2026流程调用版）"',
        'official_document: "最高人民法院《民事案件案由规定》"',
        'official_revision: "法〔2025〕226号第三次修正、法〔2025〕227号印发"',
        'effective_date: "2026-01-01"',
        'retrieved_date: "2026-07-31"',
        f'source_url: "{source_url}"',
        'default_workflow_scope: "general_contentious"',
        "first_level_count: 12",
        "second_level_count: 59",
        "third_level_count: 514",
        "fourth_level_count: 470",
        "official_total_count: 1055",
        "---",
        "",
        "# 一般民事诉讼案由清单（2026流程调用版）",
        "",
        "## 使用范围",
        "",
        "- 默认流程只调用第一至第十部分，标记为 `general_contentious`（一般争讼）。",
        "- 第十一部分标记为 `noncontentious`（非讼程序），不应与一般民事诉讼混跑。",
        "- 第十二部分标记为 `special_litigation`（特殊诉讼），应进入专门程序。",
        "- 本文件保留现行官方全部1055项案由，避免保全、仲裁司法审查、第三人撤销之诉、执行异议之诉等案件无法路由。",
        "",
        "## 调用规则",
        "",
        "1. 优先选择第四级案由；没有对应第四级案由时选择第三级，再依次向上。",
        "2. 一个案件涉及两个以上均为诉争核心的法律关系时，可以并列案由；不得仅因存在多个诉请就机械并列。",
        "3. 请求权竞合时，按照当事人实际选择行使的请求权所对应法律关系确定案由。",
        "4. 含顿号的选择性案由应按具体争议对象选择，不要照抄整个并列名称。",
        "5. 案由是案件管理和法律关系分类工具，不是起诉受理条件，也不能直接替代诉责险风险等级。",
        "6. 后续流程应保存 `workflow_scope`、`part_id`、`coa_id`、标准案由名称和原始用户表述。",
        "",
        "## 流程字段建议",
        "",
        "```yaml",
        "cause_of_action:",
        "  raw_text: 用户或材料中的原始案由",
        "  standard_name: 本清单中的标准名称",
        "  coa_id: COA-001 或 COA-008-01",
        "  official_level: 3 或 4",
        "  part_id: P01 至 P12",
        "  workflow_scope: general_contentious | noncontentious | special_litigation",
        "  confidence: high | medium | low",
        "  alternatives: []",
        "```",
        "",
        "## 一级、二级案由索引",
        "",
        "| part_id | workflow_scope | 一级案由 | 二级案由 |",
        "|---|---|---|---|",
    ]

    for section in sections:
        group_names = "<br>".join(group["title"] for group in section["groups"])
        lines.append(
            f"| P{section['index']:02d} | `{section['scope_code']}` | "
            f"{section['title']} | {group_names} |"
        )

    lines.extend(
        [
            "",
            "## 完整标准案由",
            "",
            "> `COA-xxx` 为本文件生成的稳定流程ID；其后的阿拉伯数字和括号数字为最高人民法院官方编号。",
            "",
        ]
    )

    for section in sections:
        lines.extend(
            [
                f"## {section['title']}",
                "",
                f"- `part_id`: `P{section['index']:02d}`",
                f"- `workflow_scope`: `{section['scope_code']}`",
                f"- `scope_name`: {section['scope_name']}",
                "",
            ]
        )
        for group in section["groups"]:
            lines.extend([f"### {group['title']}", ""])
            for item in group["items"]:
                coa_id = f"COA-{item['number']:03d}"
                lines.append(f"- `{coa_id}`｜{item['title']}")
                for child in item["children"]:
                    child_id = f"{coa_id}-{child['number']:02d}"
                    lines.append(f"  - `{child_id}`｜{child['title']}")
            lines.append("")

    lines.extend(
        [
            "## 来源与版本边界",
            "",
            f"- 官方来源：{source_url}",
            "- 版本：法〔2025〕226号第三次修正、法〔2025〕227号印发。",
            "- 生效日期：2026年1月1日。",
            "- 最高人民法院公布口径：12个一级案由、59个二级案由、514个三级案由、470个四级案由，合计1055项。",
            "- 本文件没有增加、删除或改写官方案由名称；仅增加流程范围标签和稳定ID。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--source-url",
        default="https://www.court.gov.cn/zixun/xiangqing/484231.html",
    )
    args = parser.parse_args()

    lines = args.source.read_text(encoding="utf-8-sig").splitlines()
    items = locate_official_list(lines)
    rendered = build_markdown(items, args.source_url)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
