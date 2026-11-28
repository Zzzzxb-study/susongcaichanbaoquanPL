#!/usr/bin/env python3
"""Tests for registered formal report names and case metadata updates."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import ModuleType


SCRIPT = Path(__file__).with_name("report_outputs.py")


def load_module() -> ModuleType:
    if not SCRIPT.is_file():
        raise AssertionError(f"missing implementation: {SCRIPT.name}")
    spec = importlib.util.spec_from_file_location("report_outputs", SCRIPT)
    if spec is None or spec.loader is None:
        raise AssertionError(f"unable to load implementation: {SCRIPT.name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReportOutputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_module()
        self.project_name = "20000101-90001-示例申请人甲公司-1234万元"

    def make_project(self, root: Path, latest_version: str = "v001") -> tuple[Path, Path, dict[str, object]]:
        project = root / self.project_name
        report_dir = project / "04-审核报告"
        report_dir.mkdir(parents=True)
        metadata: dict[str, object] = {
            "case_id": "SZX-20000101-90001",
            "project_name": self.project_name,
            "latest_review_version": latest_version,
        }
        meta_path = project / "case-meta.json"
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
        return project, meta_path, metadata

    def test_formal_report_names_use_registered_project_name(self) -> None:
        metadata = {"project_name": self.project_name}
        self.assertEqual(
            self.module.formal_report_name(metadata, "v001", ".pdf"),
            f"{self.project_name}-诉责险审核报告-v001.pdf",
        )
        self.assertEqual(
            self.module.formal_report_name(metadata, "v002", "html"),
            f"{self.project_name}-诉责险审核报告-v002.html",
        )

    def test_version_and_extension_are_strict(self) -> None:
        with self.assertRaisesRegex(ValueError, "vNNN"):
            self.module.validate_version("v1")
        with self.assertRaisesRegex(ValueError, "扩展名"):
            self.module.formal_report_name({"project_name": self.project_name}, "v001", ".docx")

    def test_find_case_meta_walks_up_from_report_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, meta_path, metadata = self.make_project(Path(tmp))
            html = meta_path.parent / "04-审核报告" / self.module.formal_report_name(metadata, "v001", ".html")
            html.write_text("<html></html>", encoding="utf-8")
            self.assertEqual(self.module.find_case_meta(html), meta_path.resolve())

    def test_html_filename_must_match_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, meta_path, metadata = self.make_project(Path(tmp))
            report_dir = meta_path.parent / "04-审核报告"
            valid = report_dir / self.module.formal_report_name(metadata, "v001", ".html")
            self.assertEqual(self.module.version_from_html_name(valid, metadata), "v001")
            with self.assertRaisesRegex(ValueError, "期望"):
                self.module.version_from_html_name(report_dir / "underwriting-review-v001.html", metadata)

    def test_register_latest_outputs_updates_registered_paths_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, metadata = self.make_project(Path(tmp))
            report_dir = project / "04-审核报告"
            markdown = report_dir / self.module.formal_report_name(metadata, "v001", ".md")
            html = report_dir / self.module.formal_report_name(metadata, "v001", ".html")
            pdf = report_dir / self.module.formal_report_name(metadata, "v001", ".pdf")
            old_tracking = project / "tracking-record.json"
            old_tracking.write_bytes(b"{}")
            markdown.write_text("report", encoding="utf-8")
            html.write_text("<html></html>", encoding="utf-8")
            pdf.write_bytes(b"pdf")

            updated = self.module.register_latest_outputs(
                meta_path,
                "v001",
                {"markdown": markdown, "html": html, "pdf": pdf},
            )

            self.assertTrue(updated)
            saved = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["latest_report_markdown"], f"04-审核报告/{markdown.name}")
            self.assertEqual(saved["latest_report_html"], f"04-审核报告/{html.name}")
            self.assertEqual(saved["latest_report_pdf"], f"04-审核报告/{pdf.name}")
            self.assertEqual(old_tracking.read_bytes(), b"{}")
            self.assertEqual(list(Path(tmp).iterdir()), [project])
            self.assertFalse(meta_path.with_suffix(".json.tmp").exists())

    def test_registering_historical_version_does_not_replace_latest_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, metadata = self.make_project(Path(tmp), latest_version="v002")
            pdf = project / "04-审核报告" / self.module.formal_report_name(metadata, "v001", ".pdf")
            pdf.write_bytes(b"pdf")
            updated = self.module.register_latest_outputs(meta_path, "v001", {"pdf": pdf})
            self.assertFalse(updated)
            saved = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertNotIn("latest_report_pdf", saved)

    def test_registered_output_must_stay_inside_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, meta_path, metadata = self.make_project(root)
            outside = root / self.module.formal_report_name(metadata, "v001", ".pdf")
            outside.write_bytes(b"pdf")
            with self.assertRaisesRegex(ValueError, "案件项目目录"):
                self.module.register_latest_outputs(meta_path, "v001", {"pdf": outside})


if __name__ == "__main__":
    unittest.main()
