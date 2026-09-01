#!/usr/bin/env python3
"""Regression tests for underwriting, company classification, and treaty checks."""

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
        cls.base_case = json.loads(
            (SCRIPT_DIR / "sample_case.json").read_text(encoding="utf-8")
        )
        cls.parameters = json.loads(
            (SKILL_DIR / "references" / "company-parameters.json").read_text(
                encoding="utf-8"
            )
        )
        cls.catalog = REVIEW_CASE.load_cause_catalog(
            SKILL_DIR / "references" / "general-civil-causes-of-action-2026.md"
        )

    def review(self, case: dict) -> dict:
        return REVIEW_CASE.review(case, self.parameters, self.catalog)

    def test_complete_baseline_has_no_automatic_objection(self) -> None:
        result = self.review(copy.deepcopy(self.base_case))
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "建议承保")
        self.assertTrue(report["结论说明"])
        self.assertTrue(report["处理要求"])
        self.assertFalse(report["补件清单"])
        self.assertFalse(report["拒保理由"])
        self.assertFalse(report["承保条件"])
        self.assertIsNone(
            re.search(r"[A-Za-z_]", json.dumps(report, ensure_ascii=False))
        )
        assessment = result["wrongful_preservation_risk_assessment"]
        self.assertEqual(assessment["amount_scope"]["potential_excess_amount"], 0)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "鼓励类")
        self.assertEqual(company["treaty_status"], "APPLICABLE")
        self.assertEqual(
            company["capacity_application"]["indicative_retention_50_percent"],
            6000000,
        )
        self.assertEqual(
            company["capacity_application"]["indicative_ceded_amount_after_cap"],
            6000000,
        )

    def test_case_review_does_not_require_policy_guarantee_or_reinsurance(self) -> None:
        case = copy.deepcopy(self.base_case)
        self.assertNotIn("policy", case)
        self.assertNotIn("insured_amount", case["preservation"])
        self.assertNotIn("identity_verified", case["applicant"])
        result = self.review(case)
        joined_gaps = "\n".join(result["data_gaps"])
        self.assertNotIn("policy", joined_gaps)
        self.assertNotIn("保单", joined_gaps)
        self.assertNotIn("保函", joined_gaps)
        self.assertNotIn("再保", joined_gaps)
        self.assertNotIn("retention", result)

    def test_high_amount_does_not_trigger_company_authority_referral(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["claim_amount"] = 80000000
        case["preservation"]["requested_amount"] = 80000000
        case["wrongful_preservation_checks"]["amount_scope"][
            "net_supportable_amount"
        ] = 80000000
        result = self.review(case)
        self.assertFalse(any("总公司" in item for item in result["referrals"]))
        self.assertFalse(any("权限" in item for item in result["referrals"]))
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "谨慎类")
        self.assertEqual(company["treaty_status"], "APPLICABLE")

    def test_missing_priority_checks_requires_documents(self) -> None:
        case = copy.deepcopy(self.base_case)
        del case["wrongful_preservation_checks"]
        result = self.review(case)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "补件后审")
        self.assertTrue(report["补件清单"])
        self.assertFalse(report["拒保理由"])
        self.assertFalse(report["承保条件"])
        for item in report["补件清单"]:
            self.assertTrue(item["缺失材料或信息"])
            self.assertTrue(item["补充责任方"])
            self.assertTrue(item["缺失影响"])
        self.assertEqual(
            result["wrongful_preservation_risk_assessment"]["status"], "MISSING"
        )

    def test_conditional_report_only_lists_verifiable_conditions(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["preservation"]["necessity_evidence"] = "weak"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "CONDITIONAL")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "条件承保")
        self.assertTrue(report["承保条件"])
        self.assertFalse(report["补件清单"])
        self.assertFalse(report["拒保理由"])
        for item in report["承保条件"]:
            self.assertTrue(item["承保条件"])

    def test_decline_report_states_numbered_reasons_and_evidence(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["limitation"] = "expired"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "DECLINE")
        report = result["中文报告"]
        self.assertEqual(report["核心结论"], "拒保")
        self.assertTrue(report["拒保理由"])
        self.assertFalse(report["补件清单"])
        self.assertFalse(report["承保条件"])
        for index, item in enumerate(report["拒保理由"], start=1):
            self.assertEqual(item["序号"], index)
            self.assertTrue(item["拒保理由"])
            self.assertTrue(item["事实依据"])
            self.assertTrue(item["规则依据"])

    def test_full_loss_triggers_review_not_automatic_decline(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["underlying_outcome"][
            "status"
        ] = "fully_rejected"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        self.assertEqual(
            result["decision_dimensions"]["review_route"],
            "SPECIALIST_REVIEW_REQUIRED",
        )
        self.assertFalse(result["decision_dimensions"]["final_recommendation_ready"])
        self.assertFalse(result["hard_stops"])
        self.assertTrue(any("不自动等于" in item for item in result["warnings"]))

    def test_verified_excess_is_factual_prompt_even_if_correction_refused(self) -> None:
        case = copy.deepcopy(self.base_case)
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = 8000000
        amount_scope["correction_status"] = "refused"
        result = self.review(case)
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        self.assertFalse(result["hard_stops"])
        self.assertEqual(
            result["wrongful_preservation_risk_assessment"]["amount_scope"][
                "potential_excess_amount"
            ],
            4000000,
        )
        self.assertTrue(any("仅作事实提示" in item for item in result["warnings"]))

    def test_low_excess_is_reported_without_threshold_decision(self) -> None:
        case = copy.deepcopy(self.base_case)
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = 11500000
        amount_scope["correction_status"] = "refused"
        result = self.review(case)
        assessment = result["wrongful_preservation_risk_assessment"]["amount_scope"]
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        self.assertEqual(assessment["status"], "POTENTIAL_EXCESS_IDENTIFIED")
        self.assertTrue(assessment["is_potential_excess"])
        self.assertEqual(assessment["potential_excess_amount"], 500000)
        self.assertTrue(any("仅作事实提示" in item for item in result["warnings"]))
        self.assertFalse(result["hard_stops"])
        self.assertFalse(result["conditions"])
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "鼓励类")
        self.assertEqual(company["treaty_status"], "APPLICABLE")
        self.assertTrue(company["classification_notes"])

    def test_one_hundred_million_is_restricted_and_outside_treaty_capacity(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["claim_amount"] = 100000000
        case["preservation"]["requested_amount"] = 100000000
        case["product_scope"]["proposed_limit"] = 100000000
        case["company_classification_inputs"]["treaty_exposure_amount"] = 100000000
        case["wrongful_preservation_checks"]["amount_scope"][
            "net_supportable_amount"
        ] = 100000000
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "限制类")
        self.assertEqual(company["treaty_status"], "OUTSIDE_CAPACITY")
        self.assertTrue(company["capacity_application"]["capacity_reasons"])

    def test_unjust_enrichment_conflict_uses_stricter_category(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["cause_of_action"].update(
            {
                "raw_text": "不当得利纠纷",
                "standard_name": "不当得利纠纷",
                "coa_id": "COA-148",
            }
        )
        case["base_dispute"]["type"] = "quasi_contract"
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "谨慎类")
        self.assertTrue(company["classification_conflicts"])
        self.assertEqual(
            [item["category"] for item in company["all_matched_categories"]],
            ["谨慎类", "鼓励类"],
        )

    def test_arbitration_is_restricted_and_treaty_excluded(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["stage"] = "arbitration"
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "限制类")
        self.assertEqual(company["treaty_status"], "EXCLUDED")

    def test_nonlisted_equity_as_asset_is_not_itself_treaty_excluded(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["preservation"]["objects"] = [
            {
                "type": "nonlisted_equity",
                "ownership": "defendant",
                "estimated_value": 12000000,
            }
        ]
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "鼓励类")
        self.assertEqual(company["treaty_status"], "APPLICABLE")

    def test_weak_evidence_is_strictly_restricted_without_auto_decline(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["evidence_strength"] = "weak"
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "严格限制类")
        self.assertNotEqual(result["screening_result"], "DECLINE")

    def test_construction_over_35m_is_restricted_and_outside_capacity(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["cause_of_action"].update(
            {
                "raw_text": "建设工程施工合同纠纷",
                "standard_name": "建设工程施工合同纠纷",
                "coa_id": "COA-120-03",
            }
        )
        case["base_dispute"].update(
            {"type": "construction_contract", "claim_amount": 36000000}
        )
        case["preservation"]["requested_amount"] = 36000000
        case["product_scope"]["proposed_limit"] = 36000000
        case["company_classification_inputs"]["treaty_exposure_amount"] = 36000000
        case["wrongful_preservation_checks"]["amount_scope"][
            "net_supportable_amount"
        ] = 36000000
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "限制类")
        self.assertEqual(company["treaty_status"], "OUTSIDE_CAPACITY")

    def test_explicit_treaty_exposure_amount_controls_capacity(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["product_scope"]["proposed_limit"] = 90000000
        case["company_classification_inputs"]["treaty_exposure_amount"] = 90000000
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "鼓励类")
        self.assertEqual(company["treaty_status"], "OUTSIDE_CAPACITY")
        self.assertEqual(
            company["capacity_application"]["exposure_amount_basis"],
            "company_classification_inputs.treaty_exposure_amount",
        )

    def test_conflicting_internal_limit_and_treaty_exposure_stays_pending(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["product_scope"]["proposed_limit"] = 12000000
        case["company_classification_inputs"]["treaty_exposure_amount"] = 90000000
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["capacity_status"], "PENDING_INFORMATION")
        self.assertEqual(company["treaty_status"], "PENDING_INFORMATION")
        self.assertEqual(
            company["capacity_application"]["exposure_amount_status"], "CONFLICT"
        )

    def test_explicit_treaty_exclusion_is_not_hidden_by_capacity_gap(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["stage"] = "arbitration"
        case["product_scope"]["proposed_limit"] = None
        del case["company_classification_inputs"]["treaty_exposure_amount"]
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["treaty_scope_status"], "EXCLUDED")
        self.assertEqual(company["capacity_status"], "PENDING_INFORMATION")
        self.assertEqual(company["treaty_status"], "EXCLUDED")

    def test_unverified_net_amount_does_not_change_treaty_scope(self) -> None:
        case = copy.deepcopy(self.base_case)
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = None
        amount_scope["calculation_verified"] = False
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        self.assertEqual(company["treaty_status"], "APPLICABLE")
        self.assertEqual(company["treaty_scope_status"], "APPLICABLE")

    def test_excess_amount_and_ratio_are_reported_without_threshold_fields(self) -> None:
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
        self.assertNotIn("monitoring_thresholds", assessment)

    def test_small_ratio_excess_does_not_create_automatic_condition(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["claim_amount"] = 1000000
        case["preservation"]["requested_amount"] = 1000000
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = 949999
        amount_scope["correction_status"] = "pending"
        result = self.review(case)
        assessment = result["wrongful_preservation_risk_assessment"]["amount_scope"]
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        self.assertEqual(assessment["potential_excess_amount"], 50001)
        self.assertFalse(result["conditions"])

    def test_large_absolute_excess_does_not_create_automatic_condition(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["claim_amount"] = 20000000
        case["preservation"]["requested_amount"] = 20000000
        amount_scope = case["wrongful_preservation_checks"]["amount_scope"]
        amount_scope["net_supportable_amount"] = 19400000
        amount_scope["correction_status"] = "pending"
        result = self.review(case)
        assessment = result["wrongful_preservation_risk_assessment"]["amount_scope"]
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        self.assertEqual(assessment["potential_excess_amount"], 600000)
        self.assertFalse(result["conditions"])

    def test_cost_estimation_is_not_part_of_input_or_output(self) -> None:
        case = copy.deepcopy(self.base_case)
        self.assertNotIn("cost_model", case)
        result = self.review(case)
        self.assertNotIn("cost_model", result)
        self.assertNotIn("total_input_estimated_damage", result["wrongful_preservation_risk_assessment"])

    def test_release_trigger_without_timeliness_assessment_requires_documents(self) -> None:
        case = copy.deepcopy(self.base_case)
        release = case["wrongful_preservation_checks"]["release_mitigation"]
        release.update(
            {
                "trigger_event": "effective_judgment_rejected_claim",
                "trigger_date": "2026-07-01",
                "known_date": "2026-07-02",
                "release_application_submitted": False,
            }
        )
        result = self.review(case)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        self.assertFalse(result["hard_stops"])
        self.assertTrue(any("timeliness_assessment" in item for item in result["data_gaps"]))

    def test_unjustified_release_delay_is_hard_stop(self) -> None:
        case = copy.deepcopy(self.base_case)
        release = case["wrongful_preservation_checks"]["release_mitigation"]
        release.update(
            {
                "trigger_event": "effective_judgment_rejected_claim",
                "trigger_date": "2026-07-01",
                "known_date": "2026-07-02",
                "release_application_submitted": False,
                "timeliness_assessment": "unjustified_delay",
            }
        )
        result = self.review(case)
        self.assertEqual(result["screening_result"], "DECLINE")
        self.assertTrue(any("无正当理由" in item for item in result["hard_stops"]))

    def test_third_party_objection_requires_referral(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["wrongful_preservation_checks"]["object_identity"][
            "third_party_objection_received"
        ] = True
        result = self.review(case)
        self.assertEqual(result["screening_result"], "NO_AUTOMATIC_OBJECTION")
        self.assertEqual(
            result["decision_dimensions"]["review_route"],
            "SPECIALIST_REVIEW_REQUIRED",
        )
        self.assertFalse(result["hard_stops"])

    def test_missing_product_scope_requires_internal_configuration_only(self) -> None:
        case = copy.deepcopy(self.base_case)
        del case["product_scope"]
        result = self.review(case)
        self.assertEqual(result["screening_result"], "PENDING_DOCUMENTS")
        joined = " ".join(result["data_gaps"])
        self.assertIn("内部拟适用产品范围配置", joined)
        self.assertIn("不要求申请人提供已出具的保单或保函", joined)

    def test_hard_stop_dominates_evidence_gap(self) -> None:
        case = copy.deepcopy(self.base_case)
        case["base_dispute"]["limitation"] = "expired"
        case["decision_evidence"] = []
        result = self.review(case)
        self.assertEqual(result["screening_result"], "DECLINE")
        self.assertEqual(
            result["decision_dimensions"]["evidence_status"], "INCOMPLETE"
        )

    def test_encouraged_cause_requires_simple_case_and_sufficient_evidence(self) -> None:
        case = copy.deepcopy(self.base_case)
        del case["company_classification_inputs"][
            "case_simple_and_evidence_sufficient"
        ]
        result = self.review(case)
        company = result["company_business_and_treaty_assessment"]
        self.assertEqual(company["company_business_category"], "一般类")
        self.assertTrue(
            any("尚未确认" in item for item in company["classification_notes"])
        )


if __name__ == "__main__":
    unittest.main()
