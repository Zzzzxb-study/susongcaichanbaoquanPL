#!/usr/bin/env python3
"""Offline tests for the MinerU intake safety and QA gate."""

from __future__ import annotations

import importlib.util
import json
import copy
import tempfile
import unittest
import zipfile
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ocr_intake", SCRIPT_DIR / "ingest_case_documents.py")
assert spec and spec.loader
ocr_intake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ocr_intake)

review_spec = importlib.util.spec_from_file_location("review_case", SCRIPT_DIR / "review_case.py")
assert review_spec and review_spec.loader
review_case = importlib.util.module_from_spec(review_spec)
review_spec.loader.exec_module(review_case)


class OcrIntakeTests(unittest.TestCase):
    def test_signed_url_is_redacted(self) -> None:
        source = "https://example.mineru.net/result.zip?token=secret&x=1"
        self.assertEqual(ocr_intake.sanitize_url(source), "https://example.mineru.net/result.zip")
        self.assertNotIn("secret", ocr_intake.sanitize_error("failed: " + source))

    def test_reject_zip_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("../escape.txt", "no")
            with self.assertRaises(ocr_intake.IntakeError):
                ocr_intake.safe_extract_zip(archive, root / "output", 1024)

    def test_rebuild_page_text_and_pass_qa(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output_root = Path(temp) / "case"
            extracted = output_root / "documents" / "001-demo-a1b2c3d4" / "mineru-output"
            extracted.mkdir(parents=True)
            (extracted / "full.md").write_text("第一页\n\n第二页", encoding="utf-8")
            content = [
                {"page_idx": 0, "type": "text", "text": "第一页具有足够长度的起诉状正文和诉讼请求。"},
                {"page_idx": 1, "type": "text", "text": "第二页具有足够长度的事实、理由以及证据说明。"},
            ]
            (extracted / "demo_content_list.json").write_text(
                json.dumps(content, ensure_ascii=False), encoding="utf-8"
            )
            document = {
                "document_id": "001-demo-a1b2c3d4",
                "source_name": "起诉状.pdf",
                "extension": ".pdf",
                "expected_page_count": 2,
                "preflight_warning": None,
            }
            qa = ocr_intake.assess_output(document, extracted, output_root, ocr_intake.DEFAULT_CONFIG)
            self.assertEqual(qa["status"], "PASS")
            self.assertEqual(qa["parsed_page_count"], 2)
            page_text = (output_root / qa["page_indexed_path"]).read_text(encoding="utf-8")
            self.assertIn("## 第 2 页", page_text)

    def test_page_mismatch_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output_root = Path(temp) / "case"
            extracted = output_root / "documents" / "001-demo" / "mineru-output"
            extracted.mkdir(parents=True)
            (extracted / "full.md").write_text("text", encoding="utf-8")
            (extracted / "demo_content_list.json").write_text(
                json.dumps([{"page_idx": 0, "text": "足够长度的页面文本用于测试页数不一致情况。"}], ensure_ascii=False),
                encoding="utf-8",
            )
            document = {
                "document_id": "001-demo",
                "source_name": "起诉状.pdf",
                "extension": ".pdf",
                "expected_page_count": 2,
                "preflight_warning": None,
            }
            qa = ocr_intake.assess_output(document, extracted, output_root, ocr_intake.DEFAULT_CONFIG)
            self.assertEqual(qa["status"], "FAIL")
            self.assertTrue(any("页数" in item for item in qa["errors"]))

    def test_ocr_fail_blocks_underwriting(self) -> None:
        case = json.loads((SCRIPT_DIR / "sample_case.json").read_text(encoding="utf-8"))
        catalog = review_case.load_cause_catalog(
            SCRIPT_DIR.parent / "references" / "general-civil-causes-of-action-2026.md"
        )
        failed = copy.deepcopy(case)
        failed["document_ingestion"]["status"] = "FAIL"
        failed["document_ingestion"]["documents"][0]["qa"]["status"] = "FAIL"
        result = review_case.review(failed, catalog)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        self.assertTrue(any("OCR" in item for item in result["data_gaps"]))

    def test_ocr_warn_refers_underwriting(self) -> None:
        case = json.loads((SCRIPT_DIR / "sample_case.json").read_text(encoding="utf-8"))
        catalog = review_case.load_cause_catalog(
            SCRIPT_DIR.parent / "references" / "general-civil-causes-of-action-2026.md"
        )
        warned = copy.deepcopy(case)
        warned["document_ingestion"]["status"] = "WARN"
        warned["document_ingestion"]["documents"][0]["qa"]["status"] = "WARN"
        result = review_case.review(warned, catalog)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertEqual(
            result["decision_dimensions"]["review_route"],
            "SPECIALIST_REVIEW_REQUIRED",
        )
        self.assertTrue(any("OCR" in item for item in result["referrals"]))

    def test_duplicate_files_are_submitted_once(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = root / "材料一.jpg"
            second = root / "材料二.jpg"
            first.write_bytes(b"same-image-content")
            second.write_bytes(b"same-image-content")
            config = ocr_intake.load_config(None)
            documents = ocr_intake.prepare_documents(
                [first, second],
                root,
                config,
                "auto",
            )
            self.assertEqual(len(documents), 1)
            self.assertEqual(documents[0]["duplicate_source_names"], ["材料二.jpg"])

    def test_matching_existing_result_is_reused(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            config = ocr_intake.load_config(None)
            document = {
                "sha256": "abc",
                "ocr_requested": True,
            }
            page_path = Path("documents/demo/page-indexed.md")
            (output / page_path).parent.mkdir(parents=True)
            (output / page_path).write_text("页码文本", encoding="utf-8")
            report = {
                "status": "PASS",
                "profile": {
                    key: config[key]
                    for key in (
                        "api_base_url",
                        "model_version",
                        "language",
                        "enable_table",
                        "enable_formula",
                    )
                },
                "documents": [{
                    "sha256": "abc",
                    "ocr_requested": True,
                    "state": "done",
                    "qa": {"page_indexed_path": page_path.as_posix()},
                }],
            }
            (output / "ingestion-result.json").write_text(
                json.dumps(report, ensure_ascii=False),
                encoding="utf-8",
            )
            reused = ocr_intake.reusable_existing_result(
                output,
                [document],
                config,
            )
            self.assertIsNotNone(reused)


if __name__ == "__main__":
    unittest.main()
