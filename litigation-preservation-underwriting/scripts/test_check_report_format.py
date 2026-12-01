#!/usr/bin/env python3
"""审核报告版式规范校验的回归测试。"""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
MODULE_PATH = SCRIPT_DIR / "check_report_format.py"
SPEC = importlib.util.spec_from_file_location("check_report_format", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load {MODULE_PATH}")
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)

BASE_STYLE = """
    .tag { display: inline-block; max-width: 100%; box-sizing: border-box;
      padding: 2px 6px; border-radius: 8px; font-size: 12px; font-weight: 700;
      white-space: normal; overflow-wrap: anywhere; text-align: center; }
    td:has(.tag) { text-align: center; }
    td.num { white-space: nowrap; }
    table.fixed { table-layout: fixed; }
    table.fixed td, table.fixed th { overflow-wrap: anywhere; word-break: break-word; }
    @media print { thead { display: table-header-group; } .tag { font-size: 10.5px; } }
"""

BASE_SECTIONS = """
  <h2>一、核心结论</h2>
  <h2>二、案件概要</h2>
  <h2>三、后续核查与缓释</h2>
  <h2>四、关键风险发现</h2>
  <h2>五、主要依据</h2>
"""


def build_report(style: str = BASE_STYLE, body: str = "", decision: str = "需专项复核") -> str:
    """Assemble a minimal but structurally valid report."""
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><style>"
        + style
        + "</style></head><body><main>"
        + BASE_SECTIONS
        + f'<div class="decision">{decision}<span class="sub">风险实质：高</span></div>'
        + body
        + "</main></body></html>"
    )


def table_with_tags(width: str, rows: int = 2) -> str:
    """Build a fixed table whose third column carries tags."""
    cells = "".join(
        f"<tr><td class=\"num\">{i + 1}</td><td>项目{i + 1}</td>"
        f"<td><span class=\"tag fact\">未发现</span></td><td>说明{i + 1}</td></tr>"
        for i in range(rows)
    )
    return (
        f'<table class="fixed"><colgroup><col style="width:44px">'
        f'<col style="width:124px"><col style="width:{width}"><col style="width:rest"></colgroup>'
        f"<thead><tr><th>#</th><th>项目</th><th>结论</th><th>说明</th></tr></thead>"
        f"<tbody>{cells}</tbody></table>"
    )


class CheckReportFormatTest(unittest.TestCase):
    """Verifies each rule fires on a targeted defect."""

    def run_check(self, document: str, name: str = "20261201-00002-示例-30万元-诉责险审核报告-v001.html"):
        """Write the document to a temp file and run the checker."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_text(document, encoding="utf-8")
            return CHECKER.check_report(path)

    def rules(self, result):
        """Collect rule identifiers of all findings."""
        return {item["rule"] for item in result["errors"]} | {item["rule"] for item in result["warnings"]}

    def test_valid_report_passes(self):
        result = self.run_check(build_report(body=table_with_tags("146px")))
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["errors"], [])

    def test_tag_nowrap_is_rejected(self):
        style = BASE_STYLE.replace("white-space: normal;", "white-space: nowrap;")
        result = self.run_check(build_report(style=style, body=table_with_tags("146px")))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("tag-nowrap", self.rules(result))

    def test_narrow_tag_column_is_rejected(self):
        result = self.run_check(build_report(body=table_with_tags("104px")))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("tag-column-narrow", self.rules(result))

    def test_empty_cell_is_rejected(self):
        body = (
            '<table><thead><tr><th>项目</th><th>结论</th></tr></thead>'
            "<tbody><tr><td>案由</td><td></td></tr></tbody></table>"
        )
        result = self.run_check(build_report(body=body))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("empty-cell", self.rules(result))

    def test_markdown_bold_residue_is_rejected(self):
        result = self.run_check(build_report(body="<p><strong>但**该房屋**即争议标的</strong></p>"))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("markdown-bold-left", self.rules(result))

    def test_placeholder_residue_is_rejected(self):
        result = self.run_check(build_report(body="<p>{{CASE_ID}}</p>"))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("placeholder-left", self.rules(result))

    def test_conclusion_outside_whitelist_is_rejected(self):
        result = self.run_check(build_report(body=table_with_tags("146px"), decision="建议拒保"))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("conclusion-vocabulary", self.rules(result))

    def test_case_id_in_filename_is_rejected(self):
        result = self.run_check(
            build_report(body=table_with_tags("146px")),
            name="SZX-20261201-00002-示例-30万元-诉责险审核报告-v001.html",
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("filename-case-id", self.rules(result))

    def test_filename_against_case_meta(self):
        document = build_report(body=table_with_tags("146px"))
        metadata = {"project_name": "20261201-00002-郭大为-30万元"}
        result = self.run_check(document)
        self.assertEqual(result["status"], "PASS")
        problems: list[dict] = []
        CHECKER.check_filename(Path("20261201-99999-他人-10万元-诉责险审核报告-v001.html"), metadata, problems)
        self.assertTrue(any(item["rule"] == "filename-project" for item in problems))

    def test_missing_section_heading_is_rejected(self):
        document = build_report(body=table_with_tags("146px")).replace("<h2>五、主要依据</h2>", "")
        result = self.run_check(document)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("section-count", self.rules(result))

    def test_missing_print_media_warns(self):
        style = BASE_STYLE.replace("@media print", "@media screen")
        result = self.run_check(build_report(style=style, body=table_with_tags("146px")))
        self.assertIn("print-media", self.rules(result))


if __name__ == "__main__":
    unittest.main()
