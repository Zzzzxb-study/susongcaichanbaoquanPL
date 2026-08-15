#!/usr/bin/env python3
"""Tests for Feishu sync manifest preparation."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("prepare_feishu_sync.py")
SPEC = importlib.util.spec_from_file_location("prepare_feishu_sync", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load {SCRIPT}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FeishuSyncTests(unittest.TestCase):
    def build_project(self, root: Path, status: str = "待补件") -> Path:
        synthetic_id = "9" * 18
        project = root / "20000102-90002-示例申请人甲-31万元"
        (project / "04-审核报告").mkdir(parents=True)
        (project / "05-补件与复审").mkdir()
        (project / "06-审批与归档").mkdir()
        (project / "case-meta.json").write_text(json.dumps({
            "case_id": "SZX-20000102-90002",
            "project_name": project.name,
            "first_received_date": "2000-01-02",
            "applicant_short_name": "示例申请人甲",
            "defendant_short_name": "示例被申请人乙",
            "current_preservation_amount": 310000,
            "current_status": status,
            "current_underwriting_conclusion": "补件后审",
            "company_business_category": "严格限制类",
            "treaty_status": "待核实",
            "latest_review_version": "v001",
            "latest_review_date": "2026-08-13"
        }, ensure_ascii=False), encoding="utf-8")
        (project / "tracking-record.json").write_text(json.dumps({
            "feishu_base_url": "https://example.feishu.cn/base/abc",
            "feishu_tables": {
                "案件台账": {"table_id": "tbl_case"},
                "审核记录": {"table_id": "tbl_review"},
                "补件任务": {"table_id": "tbl_sup"}
            }
        }, ensure_ascii=False), encoding="utf-8")
        (project / "04-审核报告" / "review-result-v001.json").write_text(json.dumps({
            "screening_result": "PENDING_DOCUMENTS",
            "document_ingestion_assessment": {"status": "PASS"},
            "cause_of_action_assessment": {"standard_name": "民间借贷纠纷"},
            "company_business_and_treaty_assessment": {"company_business_category": "严格限制类", "treaty_status": "PENDING_INFORMATION"},
            "wrongful_preservation_risk_assessment": {"amount_scope": {"net_supportable_amount": None}},
            "hard_stops": [],
            "data_gaps": [f"身份证号{synthetic_id}待核验"],
            "conditions": ["补充保全必要性证据"]
        }, ensure_ascii=False), encoding="utf-8")
        (project / "05-补件与复审" / "补件清单-v001.md").write_text("1. 借据原件；\n2. 两笔借款流水。\n", encoding="utf-8")
        return project

    def test_manifest_is_idempotent_and_secret_free(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.build_project(Path(tmp))
            review = project / "04-审核报告" / "review-result-v001.json"
            manifest = MODULE.build_manifest(project, review)
            self.assertTrue(manifest["execution"]["ready"])
            self.assertEqual(len(manifest["operations"]), 4)
            self.assertEqual(manifest["operations"][0]["key_value"], "SZX-20000102-90002")
            self.assertEqual(manifest["operations"][1]["key_value"], "REV-SZX-20000102-90002-v001")
            self.assertEqual(manifest["operations"][2]["relations"][0]["target_entity"], "case")
            serialized = json.dumps(manifest, ensure_ascii=False)
            self.assertNotIn("9" * 18, serialized)
            self.assertNotIn("app_secret", serialized.lower())

    def test_final_status_requires_approval_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.build_project(Path(tmp), status="已归档")
            review = project / "04-审核报告" / "review-result-v001.json"
            manifest = MODULE.build_manifest(project, review)
            self.assertFalse(manifest["execution"]["ready"])
            self.assertTrue(any("approval-confirmation.json" in item for item in manifest["execution"]["blockers"]))

    def test_valid_approval_unlocks_final_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.build_project(Path(tmp), status="已归档")
            (project / "06-审批与归档" / "approval-confirmation.json").write_text(json.dumps({
                "approved": True,
                "case_id": "SZX-20000102-90002",
                "approved_status": "已归档",
                "approved_by": "核保负责人",
                "approved_at": "2026-08-13 16:00:00"
            }, ensure_ascii=False), encoding="utf-8")
            review = project / "04-审核报告" / "review-result-v001.json"
            manifest = MODULE.build_manifest(project, review)
            self.assertTrue(manifest["execution"]["ready"])


if __name__ == "__main__":
    unittest.main()
