#!/usr/bin/env python3
"""行业通用诉责险案件风险审核回归测试。"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
MODULE_PATH = SCRIPT_DIR / "review_case.py"
SPEC = importlib.util.spec_from_file_location("review_case", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load {MODULE_PATH}")
REVIEW_CASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REVIEW_CASE)


class WrongfulPreservationRiskCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.base_case = json.loads((SCRIPT_DIR / "sample_case.json").read_text(encoding="utf-8"))
        cls.catalog = REVIEW_CASE.load_cause_catalog(
            SKILL_DIR / "references" / "general-civil-causes-of-action-2026.md"
        )

    def review(self, case: dict) -> dict:
        return REVIEW_CASE.review(case, self.catalog)

    def test_complete_baseline_has_no_material_risk(self) -> None:
        result = self.review(copy.deepcopy(self.base_case))
        self.assertEqual(result["screening_result"], "NO_MATERIAL_RISK_IDENTIFIED")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "暂未发现重大风险")
        self.assertTrue(report["结论说明"])
        self.assertTrue(report["处理要求"])
        self.assertFalse(report["补件清单"])
        self.assertFalse(report["重大风险"])
        self.assertFalse(report["风险缓释建议"])
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(report, ensure_ascii=False)))
        assessment = result["wrongful_preservation_risk_assessment"]
        self.assertEqual(assessment["amount_scope"]["potential_excess_amount"], 0)
        self.assertNotIn("company_business_and_treaty_assessment", result)
        self.assertNotIn("product_scope_assessment", result)

    def test_review_does_not_require_policy_guarantee_or_reinsurance(self) -> None:
        case = copy.deepcopy(self.base_case)
        self.assertNotIn("policy", case)
        self.assertNotIn("insured_amount", case["preservation"])
        result = self.review(case)
        joined_gaps = "\n".join(result["data_gaps"])
        for forbidden in ("保单", "保函", "再保", "合约"):
            self.assertNotIn(forbidden, joined_gaps)

        case.update({
            "policy": {"coverage": "excluded"},
            "product_scope": {"applicable": False},
            "company_classification_inputs": {"classification": "禁止类"},
            "reinsurance": {"capacity": 0},
            "liability_path": {"coverage_scope_status": "EXCLUDED"},
        })
        self.assertEqual(self.review(case), result)

    def test_high_amount_alone_does_not_trigger_company_authority_referral(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["claim_amount"] = 80000000
        case["preservation"]["requested_amount"] = 80000000
        case["wrongful_preservation_checks"]["amount_scope"]["net_supportable_amount"] = 80000000
        result = self.review(case)
        self.assertFalse(any("总公司" in item or "权限" in item for item in result["referrals"]))
        self.assertNotEqual(result["screening_result"], "HIGH_RISK")

    def test_missing_priority_checks_requires_documents(self) -> None:
        case = copy.deepcopy(self.base_case)
        del case["wrongful_preservation_checks"]
        result = self.review(case)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "证据不足，待补件")
        self.assertTrue(report["补件清单"])
        for item in report["补件清单"]:
            self.assertTrue(item["缺失材料或信息"])
            self.assertTrue(item["补充责任方"])
            self.assertTrue(item["缺失影响"])

    def test_mitigation_report_lists_verifiable_actions(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["preservation"]["necessity_evidence"] = "weak"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "MITIGATION_NEEDED")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "风险需缓释")
        self.assertTrue(report["风险缓释建议"])
        self.assertFalse(report["补件清单"])
        self.assertFalse(report["重大风险"])

    def test_high_risk_report_explains_risk_mechanism(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["limitation"] = "expired"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "HIGH_RISK")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "存在重大风险")
        for index, item in enumerate(report["重大风险"], start=1):
            self.assertEqual(item["序号"], index)
            self.assertTrue(item["风险事项"])
            self.assertTrue(item["事实线索"])
            self.assertTrue(item["风险成因"])

    def test_full_loss_triggers_specialist_review(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["underlying_outcome"]["status"] = "fully_rejected"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertEqual(result["decision_dimensions"]["review_route"], "SPECIALIST_REVIEW_REQUIRED")
        self.assertFalse(result["decision_dimensions"]["risk_analysis_complete"])
        self.assertFalse(result["material_risk_signals"])

    def test_weak_evidence_does_not_create_company_classification(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["evidence_strength"] = "weak"
        result = self.review(case)
        self.assertNotEqual(result["screening_result"], "HIGH_RISK")
        self.assertNotIn("company_business_and_treaty_assessment", result)

    def test_verified_excess_is_factual_prompt_only(self) -> None:
        case = copy.deepcopy(self.base_case)
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = 8000000
        amount_scope["correction_status"] = "refused"
        result = self.review(case)
        assessment = result["wrongful_preservation_risk_assessment"]["amount_scope"]
        self.assertEqual(assessment["potential_excess_amount"], 4000000)
        self.assertTrue(any("仅作事实提示" in item for item in result["warnings"]))
        self.assertFalse(result["material_risk_signals"])

    def test_excess_amount_and_ratio_have_no_decision_threshold(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["claim_amount"] = 10000000
        case["preservation"]["requested_amount"] = 10000000
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = 9500000
        amount_scope["correction_status"] = "pending"
        result = self.review(case)
        assessment = result["wrongful_preservation_risk_assessment"]["amount_scope"]
        self.assertEqual(assessment["excess_ratio_of_requested_amount"], 0.05)
        self.assertEqual(assessment["potential_excess_amount"], 500000)
        self.assertNotIn("within_monitoring_tolerance", assessment)
        self.assertNotIn("threshold_breaches", assessment)
        self.assertFalse(result["mitigation_actions"])

    def test_cost_estimation_is_not_part_of_input_or_output(self) -> None:
        case = copy.deepcopy(self.base_case)
        self.assertNotIn("cost_model", case)
        result = self.review(case)
        self.assertNotIn("cost_model", result)
        self.assertNotIn("total_input_estimated_damage", result["wrongful_preservation_risk_assessment"])

    def test_release_trigger_without_timeliness_assessment_requires_documents(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["release_mitigation"].update({
            "trigger_event": "effective_judgment_rejected_claim",
            "trigger_date": "2026-07-01",
            "known_date": "2026-07-02",
            "release_application_submitted": False,
        })
        result = self.review(case)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        self.assertTrue(any("timeliness_assessment" in item for item in result["data_gaps"]))

    def test_unjustified_release_delay_is_material_risk(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["release_mitigation"].update({
            "trigger_event": "effective_judgment_rejected_claim",
            "trigger_date": "2026-07-01",
            "known_date": "2026-07-02",
            "release_application_submitted": False,
            "timeliness_assessment": "unjustified_delay",
        })
        result = self.review(case)
        self.assertEqual(result["screening_result"], "HIGH_RISK")
        self.assertTrue(any("无正当理由" in item for item in result["material_risk_signals"]))

    def test_third_party_objection_requires_specialist_review(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["object_identity"]["third_party_objection_received"] = True
        result = self.review(case)
        self.assertEqual(result["decision_dimensions"]["review_route"], "SPECIALIST_REVIEW_REQUIRED")
        self.assertFalse(result["material_risk_signals"])

    def test_evidence_gap_preserves_material_risk_signals(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["limitation"] = "expired"
        case["decision_evidence"] = []
        result = self.review(case)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        self.assertEqual(result["decision_dimensions"]["evidence_status"], "INCOMPLETE")
        self.assertTrue(result["中文报告"]["重大风险"])
        self.assertTrue(result["中文报告"]["补件清单"])

    def test_statutory_prohibited_wage_account_subtype_triggers_risk(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["preservation"]["objects"][0]["account_subtype"] = "migrant_worker_wage_account"
        case["preservation"]["objects"][0]["correction_status"] = "pending"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertTrue(any("依法不得保全" in item for item in result["referrals"]))
        self.assertFalse(result["data_gaps"])

        case["preservation"]["objects"][0]["correction_status"] = "refused"
        refused = self.review(case)
        self.assertEqual(refused["screening_result"], "HIGH_RISK")
        self.assertTrue(any("依法不得保全" in item for item in refused["material_risk_signals"]))
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(refused["中文报告"], ensure_ascii=False)))

        trust_case = copy.deepcopy(self.base_case)
        trust_case["preservation"]["objects"][0]["account_subtype"] = "trust_property_account"
        trust_case["preservation"]["objects"][0]["correction_status"] = "refused"
        trust_res = self.review(trust_case)
        self.assertEqual(trust_res["screening_result"], "HIGH_RISK")
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(trust_res["中文报告"], ensure_ascii=False)))

    def test_prior_adverse_effective_ruling_triggers_high_risk(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["prior_adverse_effective_ruling"] = True
        result = self.review(case)
        self.assertEqual(result["screening_result"], "HIGH_RISK")
        self.assertTrue(any("权利基础已被生效裁判" in item for item in result["material_risk_signals"]))
        self.assertEqual(result["中文报告"]["重大风险"][0]["风险事项"], "权利基础已被生效裁判或决定否定")

    def test_right_invalidated_outcome_unreassessed_triggers_high_risk(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["underlying_outcome"].update({
            "status": "right_invalidated_or_negated",
            "preservation_scope_reassessed": False,
        })
        result = self.review(case)
        self.assertEqual(result["screening_result"], "HIGH_RISK")
        self.assertTrue(any("权利基础已被生效裁判" in item for item in result["material_risk_signals"]))

    def test_presale_real_estate_and_controlling_equity_trigger_specialist_review(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["preservation"]["objects"] = [
            {
                "type": "presale_or_sold_real_estate",
                "ownership": "defendant",
                "active_sale_or_financing_pending": True,
                "estimated_value": 12000000,
            },
            {
                "type": "controlling_equity",
                "ownership": "defendant",
                "estimated_value": 12000000,
            },
        ]
        result = self.review(case)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertTrue(any("presale_or_sold_real_estate" in item for item in result["referrals"]))
        self.assertTrue(any("controlling_equity" in item for item in result["referrals"]))
        self.assertTrue(any("在途销售" in item for item in result["referrals"]))
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(result["中文报告"], ensure_ascii=False)))

    def test_pretrial_renewal_and_long_duration_checks(self) -> None:
        pretrial = copy.deepcopy(self.base_case)
        pretrial["stage"] = "pre_litigation"
        pretrial["preservation"]["pretrial_urgency_documented"] = False
        pretrial["preservation"]["estimated_duration_months"] = 24
        res_pre = self.review(pretrial)
        self.assertEqual(res_pre["screening_result"], "MITIGATION_NEEDED")
        self.assertTrue(any("三十日" in item for item in res_pre["warnings"]))
        self.assertTrue(any("二十四个月" in item for item in res_pre["warnings"]))

        renewal = copy.deepcopy(self.base_case)
        renewal["stage"] = "renewal"
        res_ren = self.review(renewal)
        self.assertEqual(res_ren["screening_result"], "SPECIALIST_REVIEW")
        self.assertTrue(any("续封或续保" in item for item in res_ren["referrals"]))

    def test_ip_validity_counterclaim_offset_and_limit_frozen(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["ip_validity_adverse"] = True
        case["base_dispute"]["counterclaim_offset_deducted"] = False
        case["base_dispute"]["court_security_required"] = False
        case["preservation"]["objects"][0]["limit_frozen_specified"] = False
        result = self.review(case)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertTrue(any("知识产权权利稳定性" in item for item in result["referrals"]))
        self.assertTrue(any("尚未在保全金额中扣减" in item for item in result["referrals"]))
        self.assertTrue(any("依法可能免担保" in item for item in result["referrals"]))
        self.assertTrue(any("限额冻结" in item for item in result["mitigation_actions"]))
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(result["中文报告"], ensure_ascii=False)))

    def test_defendant_bankruptcy_and_guarantee_period_trigger_high_risk(self) -> None:
        bankrupt = copy.deepcopy(self.base_case)
        bankrupt["base_dispute"]["defendant_in_bankruptcy"] = True
        res_bk = self.review(bankrupt)
        self.assertEqual(res_bk["screening_result"], "HIGH_RISK")
        self.assertTrue(any("破产程序" in item for item in res_bk["material_risk_signals"]))
        self.assertEqual(res_bk["中文报告"]["重大风险"][0]["风险事项"], "被申请人已进入破产程序")
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(res_bk["中文报告"], ensure_ascii=False)))

        expired_guar = copy.deepcopy(self.base_case)
        expired_guar["base_dispute"]["guarantee_or_exclusion_period"] = "expired"
        res_g = self.review(expired_guar)
        self.assertEqual(res_g["screening_result"], "HIGH_RISK")
        self.assertTrue(any("保证期间或除斥期间" in item for item in res_g["material_risk_signals"]))

    def test_existing_security_and_operating_sensitivity_and_merits_grade(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["merits_grade"] = "C"
        case["preservation"]["existing_security_covers_claim"] = True
        case["preservation"]["defendant_operating_sensitivity"] = [
            "ipo_or_listed",
            "financing_or_bidding",
        ]
        result = self.review(case)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertTrue(any("争议较大档" in item for item in result["referrals"]))
        self.assertTrue(any("已有查封、抵押物" in item for item in result["referrals"]))
        self.assertTrue(any("上市或拟上市" in item for item in result["referrals"]))
        self.assertEqual(result["wrongful_preservation_risk_assessment"]["amount_scope"]["support_ratio"], 1.0)
        self.assertEqual(result["中文报告"]["案件概要"]["证据支持比例"], "100.00%")
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(result["中文报告"], ensure_ascii=False)))

    def test_veto_screening_pending_verification_blocks_clear_conclusion(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["veto_screening"] = {
            "fraud_or_collusion": "not_found",
            "defendant_in_bankruptcy": "pending_verification",
        }
        result = self.review(case)
        self.assertEqual(result["screening_result"], "SPECIALIST_REVIEW")
        self.assertTrue(any("待核实的重大否决情形" in item for item in result["referrals"]))
        summary = result["wrongful_preservation_risk_assessment"]["veto_check_summary"]
        self.assertEqual(summary["被申请人已进入破产程序"], "待核实")
        self.assertIsNone(re.search(r"[A-Za-z_]", json.dumps(result["中文报告"], ensure_ascii=False)))


if __name__ == "__main__":
    unittest.main()
