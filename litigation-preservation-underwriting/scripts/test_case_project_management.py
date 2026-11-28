#!/usr/bin/env python3
"""Tests for independent case project naming and validation."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path


SCRIPT = Path(__file__).with_name("manage_case_project.py")
SPEC = importlib.util.spec_from_file_location("manage_case_project", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load {SCRIPT}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CaseProjectTests(unittest.TestCase):
    def test_amount_labels(self) -> None:
        self.assertEqual(MODULE.format_amount_label(Decimal("310000")), "31万元")
        self.assertEqual(MODULE.format_amount_label(Decimal("310500")), "31.05万元")
        self.assertEqual(MODULE.format_amount_label(Decimal("80000000")), "8000万元")
        self.assertEqual(MODULE.format_amount_label(Decimal("5000")), "5000元")

    def test_name_sanitization(self) -> None:
        self.assertEqual(MODULE.sanitize_name("甲/公司：总部"), "甲-公司-总部")

    def test_create_and_validate_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "案件项目"
            source = Path(tmp) / "起诉状.txt"
            source.write_text("test", encoding="utf-8")
            args = argparse.Namespace(
                project_root=str(root),
                received_date="2000-01-02",
                applicant="示例申请人甲",
                preservation_amount="310000",
                case_id="SZX-20000102-90002",
                defendant="示例被申请人乙",
                cause="民间借贷纠纷",
                source=[str(source)],
                dry_run=False,
            )
            result = MODULE.create_project(args)
            self.assertEqual(result["project_name"], "20000102-90002-示例申请人甲-31万元")
            project_dir = Path(result["project_dir"])
            self.assertTrue((project_dir / "01-原始材料" / "起诉状.txt").exists())
            self.assertEqual(list(root.iterdir()), [project_dir])
            self.assertFalse((project_dir / "tracking-record.json").exists())
            validation = MODULE.validate_project(argparse.Namespace(project_dir=str(project_dir)))
            self.assertEqual(validation["status"], "PASS")

            case_path = project_dir / "03-结构化输入" / "case.json"
            shutil.copyfile(SCRIPT.with_name("sample_case.json"), case_path)
            completed = subprocess.run(
                [sys.executable, "-X", "utf8", str(SCRIPT.with_name("review_case.py")),
                 str(case_path), "--version", "v002"],
                capture_output=True, encoding="utf-8", check=True,
            )
            review_path = project_dir / "04-审核报告" / "review-result-v002.json"
            self.assertEqual(Path(json.loads(completed.stdout)["output"]), review_path)
            metadata = json.loads((project_dir / "case-meta.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["latest_review_version"], "v002")
            self.assertEqual(metadata["latest_review_result"], "04-审核报告/review-result-v002.json")
            self.assertEqual(list(root.iterdir()), [project_dir])
            self.assertFalse((project_dir / "tracking-record.json").exists())

    def test_case_id_date_must_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                MODULE.resolve_case_id("20260810", Path(tmp), "SZX-20000103-90002")


if __name__ == "__main__":
    unittest.main()
