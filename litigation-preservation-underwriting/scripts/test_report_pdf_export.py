#!/usr/bin/env python3
"""Tests for local browser export of registered underwriting report PDFs."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from pypdf import PdfWriter


SCRIPT = Path(__file__).with_name("export_report_pdf.py")


def load_module() -> ModuleType:
    if not SCRIPT.is_file():
        raise AssertionError(f"missing implementation: {SCRIPT.name}")
    scripts_dir = str(SCRIPT.parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    spec = importlib.util.spec_from_file_location("export_report_pdf", SCRIPT)
    if spec is None or spec.loader is None:
        raise AssertionError(f"unable to load implementation: {SCRIPT.name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReportPdfExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_module()
        self.project_name = "20000101-90001-示例申请人甲公司-1234万元"

    def make_case(self, root: Path) -> tuple[Path, Path, Path]:
        project = root / self.project_name
        report_dir = project / "04-审核报告"
        report_dir.mkdir(parents=True)
        metadata = {
            "case_id": "SZX-20000101-90001",
            "project_name": self.project_name,
            "latest_review_version": "v001",
        }
        meta_path = project / "case-meta.json"
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
        html = report_dir / f"{self.project_name}-诉责险审核报告-v001.html"
        html.write_text("<!doctype html><html><body>审核报告</body></html>", encoding="utf-8")
        return project, meta_path, html

    @staticmethod
    def valid_pdf(path: Path) -> None:
        writer = PdfWriter()
        writer.add_blank_page(width=595, height=842)
        with path.open("wb") as stream:
            writer.write(stream)

    def test_explicit_browser_path_has_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            explicit = Path(tmp) / "browser.exe"
            environment = Path(tmp) / "environment.exe"
            explicit.write_bytes(b"exe")
            environment.write_bytes(b"exe")
            found = self.module.discover_browser(
                explicit=explicit,
                environ={"REPORT_PDF_BROWSER": str(environment)},
                common_candidates=[],
                which=lambda _: None,
            )
            self.assertEqual(found, explicit.resolve())

    def test_environment_browser_precedes_common_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            environment = Path(tmp) / "environment.exe"
            common = Path(tmp) / "common.exe"
            environment.write_bytes(b"exe")
            common.write_bytes(b"exe")
            found = self.module.discover_browser(
                environ={"REPORT_PDF_BROWSER": str(environment)},
                common_candidates=[common],
                which=lambda _: None,
            )
            self.assertEqual(found, environment.resolve())

    def test_common_windows_paths_accept_uppercase_environment_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = root / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            paths = self.module.common_browser_paths({"PROGRAMFILES(X86)": str(root)})
            self.assertIn(expected, paths)

    def test_missing_browser_has_actionable_error(self) -> None:
        with self.assertRaisesRegex(FileNotFoundError, "--browser-path"):
            self.module.discover_browser(
                environ={},
                common_candidates=[],
                which=lambda _: None,
            )

    def test_browser_output_is_decoded_as_utf8_with_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            browser = root / "browser.exe"
            html = root / "report.html"
            output = root / "report.pdf"
            profile = root / "profile"
            browser.write_bytes(b"exe")
            html.write_text("<html></html>", encoding="utf-8")
            profile.mkdir()
            with patch.object(self.module.subprocess, "run") as run:
                self.module.run_browser(browser, html, output, profile, 30)
            command = run.call_args.args[0]
            self.assertIn("--no-sandbox", command)
            kwargs = run.call_args.kwargs
            self.assertEqual(kwargs["encoding"], "utf-8")
            self.assertEqual(kwargs["errors"], "replace")

    def test_export_publishes_registered_pdf_and_updates_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, html = self.make_case(Path(tmp))
            browser = Path(tmp) / "browser.exe"
            browser.write_bytes(b"exe")

            def fake_runner(_browser: Path, _html: Path, output: Path, _profile: Path, _timeout: int) -> None:
                self.valid_pdf(output)

            result = self.module.export_report(
                html_path=html,
                case_meta_path=meta_path,
                output_dir=None,
                browser_path=browser,
                overwrite=False,
                timeout_seconds=30,
                expected_texts=[],
                runner=fake_runner,
            )

            expected = project / "04-审核报告" / f"{self.project_name}-诉责险审核报告-v001.pdf"
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(Path(result["output"]), expected)
            self.assertEqual(result["page_count"], 1)
            self.assertTrue(result["metadata_updated"])
            saved = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["latest_report_html"], f"04-审核报告/{html.name}")
            self.assertEqual(saved["latest_report_pdf"], f"04-审核报告/{expected.name}")
            self.assertEqual(list(expected.parent.glob("*.tmp.pdf")), [])

    def test_existing_target_is_not_overwritten_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, html = self.make_case(Path(tmp))
            target = project / "04-审核报告" / f"{self.project_name}-诉责险审核报告-v001.pdf"
            target.write_bytes(b"existing")
            called = False

            def fake_runner(*_args: object) -> None:
                nonlocal called
                called = True

            with self.assertRaises(FileExistsError):
                self.module.export_report(
                    html, meta_path, None, Path(tmp) / "browser.exe", False, 30, [], fake_runner
                )
            self.assertFalse(called)
            self.assertEqual(target.read_bytes(), b"existing")

    def test_runner_failure_removes_temporary_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, html = self.make_case(Path(tmp))
            browser = Path(tmp) / "browser.exe"
            browser.write_bytes(b"exe")

            def failing_runner(_browser: Path, _html: Path, output: Path, _profile: Path, _timeout: int) -> None:
                output.write_bytes(b"partial")
                raise RuntimeError("browser failed")

            with self.assertRaisesRegex(RuntimeError, "browser failed"):
                self.module.export_report(html, meta_path, None, browser, False, 30, [], failing_runner)
            report_dir = project / "04-审核报告"
            self.assertEqual(list(report_dir.glob("*.tmp.pdf")), [])
            self.assertEqual(list(report_dir.glob("*.pdf")), [])

    def test_invalid_pdf_is_rejected_and_not_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, html = self.make_case(Path(tmp))
            browser = Path(tmp) / "browser.exe"
            browser.write_bytes(b"exe")

            def invalid_runner(_browser: Path, _html: Path, output: Path, _profile: Path, _timeout: int) -> None:
                output.write_bytes(b"not a pdf")

            with self.assertRaisesRegex(ValueError, "PDF"):
                self.module.export_report(html, meta_path, None, browser, False, 30, [], invalid_runner)
            self.assertEqual(list((project / "04-审核报告").glob("*.pdf")), [])

    def test_missing_expected_text_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, html = self.make_case(Path(tmp))
            browser = Path(tmp) / "browser.exe"
            browser.write_bytes(b"exe")

            def blank_runner(_browser: Path, _html: Path, output: Path, _profile: Path, _timeout: int) -> None:
                self.valid_pdf(output)

            with self.assertRaisesRegex(ValueError, "关键文字"):
                self.module.export_report(html, meta_path, None, browser, False, 30, ["补件后审"], blank_runner)
            self.assertEqual(list((project / "04-审核报告").glob("*.pdf")), [])

    def test_unregistered_html_name_is_rejected_before_browser_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, meta_path, registered_html = self.make_case(Path(tmp))
            html = project / "04-审核报告" / "underwriting-review-v001.html"
            registered_html.replace(html)
            called = False

            def fake_runner(*_args: object) -> None:
                nonlocal called
                called = True

            with self.assertRaisesRegex(ValueError, "期望"):
                self.module.export_report(
                    html, meta_path, None, Path(tmp) / "browser.exe", False, 30, [], fake_runner
                )
            self.assertFalse(called)


if __name__ == "__main__":
    unittest.main()
