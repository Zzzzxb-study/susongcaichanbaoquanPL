#!/usr/bin/env python3
"""Deterministic screening for litigation-preservation underwriting cases."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


DEFAULT_CAUSES_REFERENCE = (
    Path(__file__).resolve().parents[1]
    / "references"
    / "general-civil-causes-of-action-2026.md"
)

HIGH_SEVERITY_ASSETS = {
    "listed_securities",
    "perishable_goods",
    "bulk_commodity",
    "ship",
    "intangible_asset",
    "export_custom_goods",
}

SPECIAL_DISPUTES = {
    "intellectual_property",
    "maritime",
    "equity",
    "company_dissolution",
    "creditor_revocation",
    "subrogation",
    "counterclaim",
    "retrial",
}

BUSINESS_CATEGORY_RANK = {
    "一般类": 0,
    "鼓励类": 1,
    "谨慎类": 2,
    "限制类": 3,
    "严格限制类": 4,
}

ENCOURAGED_CAUSE_KEYWORDS = {
    "离婚",
    "同居关系析产",
    "抚养",
    "扶养",
    "赡养",
    "继承",
    "被继承人债务清偿",
    "物权确认",
    "返还原物",
    "遗失物返还",
    "占有物返还",
    "财产损害赔偿",
    "恢复原状",
    "占有物损害",
    "质权",
    "买卖合同",
    "网络购物",
    "定金合同",
    "房屋买卖合同",
    "民间借贷",
    "借款合同",
    "租赁合同",
    "保管合同",
    "仓储合同",
    "劳务合同",
    "追偿权",
    "劳动争议",
    "劳动合同",
    "社会保险",
    "福利待遇",
    "生命权",
    "健康权",
    "身体权",
    "交通事故",
    "用人单位责任",
    "提供劳务者",
    "产品责任",
    "医疗损害责任",
    "高度危险责任",
    "饲养动物损害责任",
    "监护人责任",
}

CAUTIOUS_CAUSE_KEYWORDS = {
    "不当得利",
    "代位权",
    "公司解散",
    "解散公司",
    "撤销权",
}

RESTRICTED_CAUSE_KEYWORDS = {
    "海事",
    "专利",
    "知识产权",
    "商标",
    "著作权",
}

RESTRICTED_ASSET_TYPES = {
    "listed_securities",
    "perishable_goods",
    "bulk_commodity",
    "ship",
    "intangible_asset",
    "inventory",
    "export_custom_goods",
}

TREATY_EXCLUDED_ASSET_TYPES = {
    "listed_securities",
    "perishable_goods",
    "bulk_commodity",
    "ship",
    "intangible_asset",
}

ADVERSE_OUTCOME_STATUSES = {
    "partially_rejected",
    "materially_reduced",
    "fully_rejected",
    "withdrawn",
    "not_accepted",
    "settled_or_paid",
    "key_evidence_adverse",
}

RELEASE_TRIGGER_EVENTS = {
    "pretrial_not_filed_within_30_days",
    "arbitration_not_accepted_or_withdrawn",
    "arbitration_claim_rejected",
    "court_not_accepted_or_withdrawn",
    "effective_judgment_rejected_claim",
    "other_legal_release_event",
}

LEGACY_DISPUTE_TO_CAUSE = {
    "sales_contract": "买卖合同纠纷",
    "construction_contract": "建设工程合同纠纷",
    "construction": "建设工程合同纠纷",
    "equity": "股权转让纠纷",
    "creditor_revocation": "债权人撤销权纠纷",
    "subrogation": "债权人代位权纠纷",
}

SPECIALIST_PARTS = {"P05", "P06", "P08"}
SPECIALIST_CAUSE_KEYWORDS = {
    "建设工程",
    "股权",
    "公司",
    "证券",
    "期货",
    "信托",
    "票据",
    "信用证",
    "独立保函",
    "破产",
    "解散",
    "清算",
    "知识产权",
    "专利",
    "商标",
    "著作权",
    "数据",
    "网络虚拟财产",
    "海事",
    "船舶",
}

CAUSE_LINE_RE = re.compile(
    r"^(?P<indent>\s*)- `(?P<coa_id>COA-\d{3}(?:-\d{2})?)`｜(?P<title>.+)$"
)
PART_ID_RE = re.compile(r"^- `part_id`: `(?P<part_id>P\d{2})`$")
WORKFLOW_SCOPE_RE = re.compile(
    r"^- `workflow_scope`: `(?P<scope>[a-z_]+)`$"
)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def normalize_cause_name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    text = re.sub(r"^\d+\.", "", text)
    text = re.sub(r"^（\d+）", "", text)
    return re.sub(r"\s+", "", text)


def cause_match_key(value: Any) -> str:
    return normalize_cause_name(value).translate(
        str.maketrans({"(": "（", ")": "）", "，": "、"})
    )


def load_cause_catalog(path: Path) -> dict[str, Any]:
    """Parse the workflow IDs and official names from the bundled Markdown."""
    by_id: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}
    part_id: str | None = None
    workflow_scope: str | None = None
    second_level_category: str | None = None

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.rstrip()
        part_match = PART_ID_RE.match(line)
        if part_match:
            part_id = part_match.group("part_id")
            second_level_category = None
            continue
        scope_match = WORKFLOW_SCOPE_RE.match(line)
        if scope_match:
            workflow_scope = scope_match.group("scope")
            continue
        if line.startswith("### "):
            second_level_category = line[4:].strip()
            continue
        cause_match = CAUSE_LINE_RE.match(line)
        if not cause_match:
            continue
        if part_id is None or workflow_scope is None or second_level_category is None:
            raise ValueError(f"Cause entry appears outside a complete hierarchy: {line}")

        coa_id = cause_match.group("coa_id")
        official_text = cause_match.group("title").strip()
        standard_name = normalize_cause_name(official_text)
        official_level = 4 if coa_id.count("-") == 2 else 3
        entry = {
            "coa_id": coa_id,
            "standard_name": standard_name,
            "official_level": official_level,
            "part_id": part_id,
            "workflow_scope": workflow_scope,
            "second_level_category": second_level_category,
        }
        by_id[coa_id] = entry
        by_name.setdefault(cause_match_key(standard_name), []).append(entry)

    if len([key for key in by_id if key.count("-") == 1]) != 514:
        raise ValueError("Cause reference does not contain 514 third-level causes")
    if len([key for key in by_id if key.count("-") == 2]) != 470:
        raise ValueError("Cause reference does not contain 470 fourth-level causes")
    return {"by_id": by_id, "by_name": by_name}


def cause_underwriting_route(entry: dict[str, Any] | None) -> dict[str, Any]:
    if entry is None:
        return {
            "risk_route": "unclassified",
            "review_focus": ["补充并核实基础案件案由后再确定专项审查路径"],
            "decision_effect": "案由未识别，不得据此作出承保结论",
        }

    part_id = entry["part_id"]
    scope = entry["workflow_scope"]
    name = entry["standard_name"]
    focuses: list[str] = []

    if scope == "noncontentious":
        route = "noncontentious_route"
        focuses.extend(
            [
                "该案由属于非讼程序，核对其是否误填为基础争议案由",
                "另行识别引发财产保全申请的基础实体争议",
            ]
        )
    elif scope == "special_litigation":
        route = "special_litigation_route"
        focuses.extend(
            [
                "进入特殊诉讼程序专项审查",
                "核对诉权基础、程序资格及其与保全请求的直接关系",
            ]
        )
    elif part_id in SPECIALIST_PARTS or any(
        keyword in name for keyword in SPECIALIST_CAUSE_KEYWORDS
    ):
        route = "specialist_review"
        focuses.extend(
            [
                "适用专项案型审查清单并核对专业法律关系",
                "不得以案由标签替代权利基础、证据强度和保全适当性审查",
            ]
        )
    elif part_id in {"P02", "P07", "P10"}:
        route = "enhanced_review"
        focuses.extend(
            [
                "强化共有财产、第三人权益或人身权益相关损失路径审查",
                "核对该类案件的特殊程序规则及财产保全适用条件",
            ]
        )
    else:
        route = "standard_review"
        focuses.append("按一般争讼案件标准流程审核")

    return {
        "risk_route": route,
        "review_focus": focuses,
        "decision_effect": "案由仅决定审查路径和重点，不单独决定承保、拒保或费率",
    }


def resolve_cause_of_action(
    case: dict[str, Any], catalog: dict[str, Any]
) -> tuple[dict[str, Any], list[str], list[str], list[str]]:
    """Resolve a supplied cause without pretending to infer disputed facts."""
    cause = case.get("cause_of_action")
    base = case.get("base_dispute") or {}
    data_gaps: list[str] = []
    referrals: list[str] = []
    warnings: list[str] = []
    if not isinstance(cause, dict):
        cause = {}

    raw_text = cause.get("raw_text") or cause.get("court_recorded_name")
    submitted_name = cause.get("standard_name")
    submitted_id = cause.get("coa_id")
    source_evidence = cause.get("source_evidence") or []
    if isinstance(source_evidence, str):
        source_evidence = [source_evidence]
    if not source_evidence:
        add_unique(warnings, "未记录案由判断依据材料，需补充起诉状、诉请或基础法律关系出处")

    matched: dict[str, Any] | None = None
    status = "MISSING"
    confidence = "low"
    match_basis: str | None = None
    alternatives: list[dict[str, Any]] = []

    if submitted_id:
        matched = catalog["by_id"].get(str(submitted_id).upper())
        if matched:
            status = "MATCHED"
            confidence = "high"
            match_basis = "validated_coa_id"
            matched_key = cause_match_key(matched["standard_name"])
            submitted_key = cause_match_key(submitted_name)
            raw_key = cause_match_key(raw_text)
            if submitted_key and submitted_key != matched_key:
                status = "CONFLICT"
                confidence = "low"
                add_unique(
                    referrals,
                    "案由ID与输入名称不一致，需回看起诉状、诉请和基础法律关系",
                )
            elif raw_key and raw_key != matched_key and not submitted_key:
                status = "CONFLICT"
                confidence = "low"
                add_unique(
                    referrals,
                    "案由ID与原始案由不一致，且未提供标准化判断，需人工复核",
                )
            elif raw_key and raw_key != matched_key:
                add_unique(
                    warnings,
                    "原始案由与标准案由不同，已保留原文；需在审核意见中说明标准化依据",
                )
        else:
            status = "INVALID_ID"
            add_unique(data_gaps, f"案由ID不在现行目录：{submitted_id}")

    if matched is None and status != "INVALID_ID":
        for candidate_value, basis in (
            (submitted_name, "exact_standard_name"),
            (raw_text, "exact_raw_text"),
        ):
            candidate_name = cause_match_key(candidate_value)
            matches = catalog["by_name"].get(candidate_name, [])
            if len(matches) == 1:
                matched = matches[0]
                status = "MATCHED"
                confidence = "high" if basis == "exact_standard_name" else "medium"
                match_basis = basis
                break
            if len(matches) > 1:
                status = "AMBIGUOUS"
                alternatives = matches[:5]
                add_unique(referrals, "案由名称对应多个官方条目，需结合诉请和法律关系确定")
                break

    if matched is None and status == "MISSING":
        legacy_name = LEGACY_DISPUTE_TO_CAUSE.get(base.get("type"))
        legacy_matches = (
            catalog["by_name"].get(cause_match_key(legacy_name), [])
            if legacy_name
            else []
        )
        if len(legacy_matches) == 1:
            matched = legacy_matches[0]
            status = "INFERRED_FROM_LEGACY_TYPE"
            confidence = "medium"
            match_basis = "base_dispute.type_mapping"
            add_unique(
                warnings,
                "案由由旧版base_dispute.type映射，须以起诉状记载和实际法律关系复核",
            )

    if matched is None and status == "MISSING":
        search_name = cause_match_key(submitted_name or raw_text)
        if search_name:
            candidates = [
                entry
                for name, entries in catalog["by_name"].items()
                if search_name in name or name in search_name
                for entry in entries
            ]
            deduplicated = {entry["coa_id"]: entry for entry in candidates}
            alternatives = list(deduplicated.values())[:5]
            status = "AMBIGUOUS" if alternatives else "UNMATCHED"
            if alternatives:
                add_unique(referrals, "案由仅能模糊匹配，需根据诉请及基础法律关系人工定案由")
            else:
                add_unique(data_gaps, "输入案由无法匹配现行《民事案件案由规定》")
        else:
            add_unique(data_gaps, "缺少基础案件案由：cause_of_action.raw_text或coa_id")

    assessment = {
        "status": status,
        "raw_text": raw_text,
        "submitted_standard_name": submitted_name,
        "coa_id": matched.get("coa_id") if matched else None,
        "standard_name": matched.get("standard_name") if matched else None,
        "official_level": matched.get("official_level") if matched else None,
        "part_id": matched.get("part_id") if matched else None,
        "workflow_scope": matched.get("workflow_scope") if matched else None,
        "second_level_category": (
            matched.get("second_level_category") if matched else None
        ),
        "confidence": confidence,
        "match_basis": match_basis,
        "source_evidence": source_evidence,
        "alternatives": alternatives,
        "underwriting_effect": cause_underwriting_route(matched),
    }
    return assessment, data_gaps, referrals, warnings


def get_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def add_unique(items: list[str], message: str) -> None:
    if message not in items:
        items.append(message)


def assess_company_business_and_treaty(
    case: dict[str, Any],
    cause_assessment: dict[str, Any],
    wrongful_assessment: dict[str, Any],
    requested_amount: float | None,
    parameters: dict[str, Any],
) -> dict[str, Any]:
    """Apply company guideline categories and treaty summary as separate dimensions."""
    base = case.get("base_dispute") or {}
    preservation = case.get("preservation") or {}
    applicant = case.get("applicant") or {}
    inputs = case.get("company_classification_inputs") or {}
    if not isinstance(inputs, dict):
        inputs = {}

    policy = parameters.get("company_business_policy_2026") or {}
    cautious_threshold = get_number(policy.get("cautious_amount_threshold")) or 50000000.0
    restricted_threshold = get_number(policy.get("restricted_amount_threshold")) or 100000000.0
    treaty_capacity = get_number(policy.get("treaty_capacity_per_risk")) or 80000000.0
    construction_capacity = get_number(policy.get("construction_capacity")) or 35000000.0
    outside_treaty_cap = get_number(policy.get("outside_treaty_business_cap")) or 5000000.0
    retention_ratio = get_number(policy.get("retention_ratio"))
    cession_ratio = get_number(policy.get("cession_ratio"))
    cession_cap = get_number(policy.get("cession_cap")) or 40000000.0
    retention_ratio = 0.5 if retention_ratio is None else retention_ratio
    cession_ratio = 0.5 if cession_ratio is None else cession_ratio

    treaty_exposure_amount = get_number(inputs.get("treaty_exposure_amount"))
    if treaty_exposure_amount is None:
        treaty_exposure_amount = requested_amount
        exposure_amount_basis = "请求保全金额暂作最大保险责任金额的代理值；实际保额不同时须重新计算"
    else:
        exposure_amount_basis = "company_classification_inputs.treaty_exposure_amount"

    cause_name = str(cause_assessment.get("standard_name") or "")
    cause_status = str(cause_assessment.get("status") or "")
    dispute_type = str(base.get("type") or "")
    stage = str(case.get("stage") or "")
    objects = preservation.get("objects") or []
    if not isinstance(objects, list):
        objects = []

    matches: dict[str, list[str]] = {
        "鼓励类": [],
        "谨慎类": [],
        "限制类": [],
        "严格限制类": [],
    }
    conflicts: list[str] = []

    if cause_name and any(keyword in cause_name for keyword in ENCOURAGED_CAUSE_KEYWORDS):
        matches["鼓励类"].append(f"案由“{cause_name}”列入原指引鼓励业务范围")
    if "不当得利" in cause_name:
        matches["鼓励类"].append("原指引鼓励业务表同时列有不当得利纠纷")
        conflicts.append("不当得利纠纷在原指引中同时列为鼓励类和谨慎类，按最严格分类优先取谨慎类")
    if cause_name and any(keyword in cause_name for keyword in CAUTIOUS_CAUSE_KEYWORDS):
        matches["谨慎类"].append(f"案由“{cause_name}”列入原指引谨慎业务范围")
    if dispute_type == "equity" or inputs.get("nonlisted_equity_dispute") is True:
        matches["谨慎类"].append("属于非上市公司股权纠纷")
    if requested_amount is not None and requested_amount >= cautious_threshold:
        if requested_amount < restricted_threshold:
            matches["谨慎类"].append("请求保全金额达到5000万元但未达到1亿元")
        else:
            matches["限制类"].append("请求保全金额达到1亿元")
    construction_scenario = str(inputs.get("construction_scenario") or "")
    if construction_scenario == "owner_sues_contractor_quality_or_accident":
        matches["谨慎类"].append("发包方起诉施工方并主张工程质量或事故责任")
    if construction_scenario == "owner_sues_actual_contractor_overpayment_or_delay":
        matches["限制类"].append("发包方起诉实际施工方并主张返还超付款或逾期违约金")

    if cause_name and any(keyword in cause_name for keyword in RESTRICTED_CAUSE_KEYWORDS):
        matches["限制类"].append(f"案由“{cause_name}”属于原指引限制的海事/知识产权类业务")
    if dispute_type in {"maritime", "intellectual_property", "counterclaim", "retrial"}:
        matches["限制类"].append(f"基础案件类型“{dispute_type}”属于限制业务")
    if stage == "arbitration":
        matches["限制类"].append("仲裁案件在原指引中列为合约除外及限制业务")
    if inputs.get("counterclaim_or_counter_arbitration") is True:
        matches["限制类"].append("属于反诉或反仲裁业务")
    if inputs.get("retrial_case") is True:
        matches["限制类"].append("属于再审案件")

    restricted_assets: list[str] = []
    treaty_excluded_assets: list[str] = []
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        obj_type = str(obj.get("type") or "")
        if obj_type in RESTRICTED_ASSET_TYPES or obj.get("restricted_asset_under_company_policy") is True:
            restricted_assets.append(obj_type or "未命名限制标的")
        if obj.get("pre_sold_or_presold_real_estate") is True:
            restricted_assets.append("pre_sold_or_presold_real_estate")
            treaty_excluded_assets.append("pre_sold_or_presold_real_estate")
        if obj.get("third_party_sold_real_estate") is True:
            restricted_assets.append("third_party_sold_real_estate")
        if obj.get("seasonal_goods") is True:
            restricted_assets.append("seasonal_goods")
            treaty_excluded_assets.append("seasonal_goods")
        if obj.get("securities_settlement_fund") is True:
            restricted_assets.append("securities_settlement_fund")
        if obj_type in TREATY_EXCLUDED_ASSET_TYPES or obj.get("treaty_excluded_asset") is True:
            treaty_excluded_assets.append(obj_type or "未命名合约除外标的")
    if restricted_assets:
        matches["限制类"].append("保全标的命中限制清单：" + "、".join(dict.fromkeys(restricted_assets)))

    amount_scope = wrongful_assessment.get("amount_scope") or {}
    submitted_amount_scope = (
        (case.get("wrongful_preservation_checks") or {}).get("amount_scope") or {}
    )
    if not isinstance(submitted_amount_scope, dict):
        submitted_amount_scope = {}
    potential_excess = get_number(amount_scope.get("potential_excess_amount"))
    asset_indivisible = preservation.get("asset_indivisible") is True
    if potential_excess is not None and potential_excess > 0:
        matches["限制类"].append("存在疑似超额保全；即使处于案件监控阈值内，原指引仍将其列为合约除外业务")
    if dispute_type in {"construction", "construction_contract"} and requested_amount is not None and requested_amount > construction_capacity:
        matches["限制类"].append("建设工程施工合同业务金额超过3500万元")

    strict_reasons = {
        "诉讼时效已确认届满": base.get("limitation") == "expired",
        "原告或被告主体明显不适格": base.get("standing") == "defective" or inputs.get("defendant_standing_defective") is True,
        "法院明显无管辖权": base.get("jurisdiction") == "defective",
        "关键证据证明力不足": base.get("evidence_strength") == "weak",
        "事实不清或案情复杂": inputs.get("facts_unclear_or_complex") is True,
        "适用法律不清": inputs.get("law_uncertain") is True,
        "属于反担保、执行担保、行为担保、证据保全或解除保全业务": inputs.get("strictly_restricted_guarantee_type") is True,
    }
    matches["严格限制类"].extend(reason for reason, hit in strict_reasons.items() if hit)

    matched_categories = [category for category, reasons in matches.items() if reasons]
    if matched_categories:
        primary_category = max(matched_categories, key=lambda item: BUSINESS_CATEGORY_RANK[item])
    else:
        primary_category = "一般类"
        matches["一般类"] = ["未命中原指引明列的鼓励、谨慎、限制或严格限制条目，按内部兜底一般类待人工确认"]
        matched_categories = ["一般类"]

    missing_treaty_inputs: list[str] = []
    if cause_status in {"MISSING", "INVALID_ID", "UNMATCHED", "AMBIGUOUS", "CONFLICT"}:
        missing_treaty_inputs.append("有效标准案由")
    if requested_amount is None:
        missing_treaty_inputs.append("请求保全金额")
    if not stage:
        missing_treaty_inputs.append("诉讼/仲裁程序类型")
    if not objects:
        missing_treaty_inputs.append("拟保全标的")
    if submitted_amount_scope.get("calculation_verified") is not True or get_number(
        submitted_amount_scope.get("net_supportable_amount")
    ) is None:
        missing_treaty_inputs.append("审慎可支持债权净额及超额保全核验")

    treaty_exclusions: list[str] = []
    conduct = (case.get("wrongful_preservation_checks") or {}).get("conduct_and_disclosure") or {}
    if applicant.get("fraud_or_collusion_indicator") is True or conduct.get("collusion_indicator") is True:
        treaty_exclusions.append("被保险人与被告人存在恶意串通迹象")
    if inputs.get("defendant_intentional_or_gross_negligence_loss") is True:
        treaty_exclusions.append("损失由诉讼财产保全被告人的故意或重大过失造成")
    if inputs.get("unapproved_settlement_or_negotiation") is True:
        treaty_exclusions.append("未经分出人同意达成商谈、调解或和解结果")
    if potential_excess is not None and potential_excess > 0 and not asset_indivisible:
        treaty_exclusions.append("保全申请金额超过审慎可支持债权净额且目标资产可分")
    if dispute_type in {"maritime", "intellectual_property", "equity"} or any(
        keyword in cause_name for keyword in RESTRICTED_CAUSE_KEYWORDS
    ):
        treaty_exclusions.append("纠纷类型属于海事、知识产权或股权合约除外")
    if inputs.get("counter_guarantee_dispute") is True:
        treaty_exclusions.append("属于反担保纠纷")
    if stage == "arbitration":
        treaty_exclusions.append("仲裁案件属于合约除外")
    if treaty_excluded_assets:
        treaty_exclusions.append("保全标的属于合约除外：" + "、".join(dict.fromkeys(treaty_excluded_assets)))

    capacity_reasons: list[str] = []
    outside_capacity = False
    if treaty_exposure_amount is not None and treaty_exposure_amount > treaty_capacity:
        outside_capacity = True
        capacity_reasons.append("最大保险责任金额超过单一危险单位8000万元合约容量")
    if dispute_type in {"construction", "construction_contract"} and treaty_exposure_amount is not None and treaty_exposure_amount > construction_capacity:
        outside_capacity = True
        capacity_reasons.append("建设工程施工合同纠纷最大保险责任金额超过3500万元合约容量")

    if missing_treaty_inputs:
        treaty_status = "PENDING_INFORMATION"
        treaty_reasons = ["缺少判断合约适用所需信息：" + "、".join(missing_treaty_inputs)]
    elif treaty_exclusions:
        treaty_status = "EXCLUDED"
        treaty_reasons = treaty_exclusions
    elif outside_capacity:
        treaty_status = "OUTSIDE_CAPACITY"
        treaty_reasons = capacity_reasons
    else:
        treaty_status = "APPLICABLE"
        treaty_reasons = ["现有案由、程序、金额及保全标的未命中指引摘要中的合约除外或容量限制"]

    indicative_retention = round(treaty_exposure_amount * retention_ratio, 2) if treaty_exposure_amount is not None else None
    indicative_share = round(treaty_exposure_amount * cession_ratio, 2) if treaty_exposure_amount is not None else None
    indicative_cession = min(indicative_share, cession_cap) if indicative_share is not None else None

    return {
        "source": "《诉讼财产保全责任保险核保指引.docx》第十九章及其2026年度摘要",
        "evidence_level": "GUIDELINE_SUMMARY_ONLY_NOT_TREATY_WORDING",
        "company_business_category": primary_category,
        "classification_reasons": matches.get(primary_category, []),
        "all_matched_categories": [
            {"category": category, "reasons": matches.get(category, [])}
            for category in sorted(matched_categories, key=lambda item: BUSINESS_CATEGORY_RANK[item], reverse=True)
        ],
        "classification_conflicts": conflicts,
        "category_decision_effect": "业务分类须在报告标记并解释，但不得替代案件风险结论",
        "treaty_status": treaty_status,
        "treaty_reasons": treaty_reasons,
        "capacity_application": {
            "requested_amount": requested_amount,
            "treaty_exposure_amount": treaty_exposure_amount,
            "exposure_amount_basis": exposure_amount_basis,
            "treaty_capacity_per_risk": treaty_capacity,
            "construction_capacity": construction_capacity,
            "retention_ratio": retention_ratio,
            "cession_ratio": cession_ratio,
            "cession_cap": cession_cap,
            "indicative_retention_50_percent": indicative_retention,
            "indicative_treaty_share_50_percent": indicative_share,
            "indicative_ceded_amount_after_cap": indicative_cession,
            "capacity_reasons": capacity_reasons,
        },
        "outside_treaty_cap": {
            "cap": outside_treaty_cap,
            "within_cap": treaty_exposure_amount <= outside_treaty_cap if treaty_exposure_amount is not None and treaty_status == "EXCLUDED" else None,
            "decision_effect": "仅为合约外业务限额提示，不代表自动可承保",
        },
        "claims_conditions": [
            "损失须由最终且不可上诉的判决确认；调解或和解结果不当然满足合约条件",
            "未经分出人同意达成的商谈、调解或和解结果不属于当然适用范围",
        ],
        "disclaimer": "本判断依据核保指引中的合约摘要，不等同于对再保合约原文、批单或实际分保确认的法律解释。",
    }


def assess_document_ingestion(
    case: dict[str, Any],
    data_gaps: list[str],
    referrals: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    ingestion = case.get("document_ingestion")
    if ingestion is None:
        return {
            "status": "NOT_PROVIDED",
            "decision_effect": "未声明OCR接入；如输入来自原始文档，应补充材料接入记录",
        }
    if not isinstance(ingestion, dict):
        add_unique(data_gaps, "document_ingestion必须是对象")
        return {"status": "INVALID", "decision_effect": "停止自动审核"}

    status = str(ingestion.get("status") or "").upper()
    if status not in {"PASS", "WARN", "FAIL"}:
        add_unique(data_gaps, "缺少有效OCR质量状态：document_ingestion.status")
    elif status == "FAIL":
        add_unique(data_gaps, "OCR质量未通过，须补件、重做解析或人工整理后再审")
    elif status == "WARN":
        add_unique(referrals, "OCR质量存在警告，须人工核对异常页和关键字段")
        add_unique(warnings, "不得把WARN状态的OCR字段直接认定为已证实事实")

    documents = ingestion.get("documents") or []
    if not isinstance(documents, list):
        add_unique(data_gaps, "document_ingestion.documents必须是数组")
        documents = []
    failed_documents: list[str] = []
    warned_documents: list[str] = []
    for item in documents:
        if not isinstance(item, dict):
            continue
        name = str(item.get("source_name") or item.get("document_id") or "未命名材料")
        state = str(item.get("state") or "done").lower()
        qa = item.get("qa") if isinstance(item.get("qa"), dict) else {}
        qa_status = str(qa.get("status") or status).upper()
        if state == "failed" or qa_status == "FAIL":
            failed_documents.append(name)
        elif qa_status == "WARN":
            warned_documents.append(name)
    if failed_documents:
        add_unique(data_gaps, "以下材料解析失败或质量不合格：" + "、".join(failed_documents[:10]))
    if warned_documents:
        add_unique(referrals, "以下材料需要OCR人工复核：" + "、".join(warned_documents[:10]))

    conflicts: list[str] = []
    ocr_only: list[str] = []
    verifications = ingestion.get("critical_field_verifications") or []
    if isinstance(verifications, list):
        for item in verifications:
            if not isinstance(item, dict):
                continue
            field = str(item.get("field") or "未命名关键字段")
            verification_status = str(item.get("verification_status") or "")
            if verification_status == "conflict":
                conflicts.append(field)
            elif verification_status == "ocr_only":
                ocr_only.append(field)
    if conflicts:
        add_unique(data_gaps, "OCR与原件或材料之间存在关键字段冲突：" + "、".join(conflicts[:10]))
    if ocr_only:
        add_unique(warnings, "以下关键字段仅经OCR提取，尚未回看原件：" + "、".join(ocr_only[:10]))

    return {
        "status": status or "INVALID",
        "document_count": len(documents),
        "failed_documents": failed_documents,
        "warned_documents": warned_documents,
        "critical_field_conflicts": conflicts,
        "critical_fields_ocr_only": ocr_only,
        "decision_effect": (
            "FAIL或关键字段冲突进入补件；WARN进入人工复核；PASS仍不免除关键字段原件核验"
        ),
    }


def assess_wrongful_preservation_checks(
    case: dict[str, Any],
    preservation: dict[str, Any],
    requested_amount: float | None,
    parameters: dict[str, Any],
    hard_stops: list[str],
    referrals: list[str],
    conditions: list[str],
    data_gaps: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    """Assess four priority wrongful-preservation risk scenarios."""
    checks = case.get("wrongful_preservation_checks")
    if not isinstance(checks, dict):
        add_unique(data_gaps, "缺少四类申请保全错误重点核验：wrongful_preservation_checks")
        return {
            "status": "MISSING",
            "decision_effect": "补齐金额、基础案件结果、对象权属及解除减损核验后再审",
        }

    amount_scope = checks.get("amount_scope")
    if not isinstance(amount_scope, dict):
        add_unique(data_gaps, "wrongful_preservation_checks.amount_scope必须是对象")
        amount_scope = {}
    net_supportable = get_number(amount_scope.get("net_supportable_amount"))
    calculation_verified = amount_scope.get("calculation_verified")
    correction_status = str(amount_scope.get("correction_status") or "")
    tolerance = parameters.get("excess_preservation_tolerance") or {}
    max_excess_ratio = get_number(tolerance.get("max_ratio_of_requested_amount"))
    max_excess_amount = get_number(tolerance.get("max_absolute_amount"))
    if max_excess_ratio is None:
        max_excess_ratio = 0.05
    if max_excess_amount is None:
        max_excess_amount = 500000.0
    if net_supportable is None:
        add_unique(data_gaps, "缺少审慎可支持债权净额：amount_scope.net_supportable_amount")
    if calculation_verified is not True:
        add_unique(data_gaps, "可支持债权净额尚未逐项核验或缺少核验状态")

    excess_amount: float | None = None
    excess_ratio: float | None = None
    within_monitoring_tolerance: bool | None = None
    threshold_breaches: list[str] = []
    amount_status = "NOT_ASSESSED"
    if requested_amount is not None and net_supportable is not None:
        excess_amount = round(max(requested_amount - net_supportable, 0), 2)
        if excess_amount > 0:
            excess_ratio = (
                round(excess_amount / requested_amount, 8)
                if requested_amount > 0
                else None
            )
            ratio_within = (
                excess_ratio is not None and excess_ratio <= max_excess_ratio
            )
            amount_within = excess_amount <= max_excess_amount
            within_monitoring_tolerance = ratio_within and amount_within
            if not ratio_within:
                threshold_breaches.append("ratio")
            if not amount_within:
                threshold_breaches.append("absolute_amount")

            if within_monitoring_tolerance:
                amount_status = "WITHIN_MONITORING_TOLERANCE"
                add_unique(
                    warnings,
                    "疑似超额同时未超过请求保全金额的5%和50万元，允许继续审核，"
                    "但须在报告中提示并动态监控",
                )
            elif preservation.get("asset_indivisible") is True:
                amount_status = "ABOVE_TOLERANCE_SPECIAL_REVIEW"
                add_unique(referrals, "请求保全金额高于审慎可支持债权净额且标的不可分")
                add_unique(conditions, "形成不可分财产估值、必要性、限额冻结及替代财产方案")
            elif correction_status == "refused":
                amount_status = "ABOVE_TOLERANCE_REFUSED"
                add_unique(
                    hard_stops,
                    "疑似超额保全超过5%或50万元监控阈值，申请人拒绝出单前缩减",
                )
            elif correction_status not in {"reduced_before_binding", "replacement_or_limit_freeze"}:
                amount_status = "ABOVE_TOLERANCE_REQUIRES_CORRECTION"
                add_unique(conditions, "出单前将请求保全金额缩减至审慎可支持债权净额或完成限额冻结/换封")
                if not correction_status:
                    add_unique(data_gaps, "疑似超额超过监控阈值但缺少amount_scope.correction_status")
            else:
                amount_status = "ABOVE_TOLERANCE_CORRECTED"
        else:
            amount_status = "NO_EXCESS_IDENTIFIED"
            within_monitoring_tolerance = True

    outcome = checks.get("underlying_outcome")
    if not isinstance(outcome, dict):
        add_unique(data_gaps, "wrongful_preservation_checks.underlying_outcome必须是对象")
        outcome = {}
    outcome_status = str(outcome.get("status") or "")
    if not outcome_status:
        add_unique(data_gaps, "缺少基础诉讼结果状态：underlying_outcome.status")
    if outcome.get("legal_and_evidence_basis_reassessed") is None:
        add_unique(data_gaps, "缺少基础诉讼法律与证据基础重新评估状态")
    if outcome.get("preservation_scope_reassessed") is None:
        add_unique(data_gaps, "缺少保全范围重新评估状态")
    if outcome_status in ADVERSE_OUTCOME_STATUSES:
        add_unique(referrals, f"基础诉讼结果或证据发生不利变化：{outcome_status}")
        add_unique(
            warnings,
            "基础诉讼败诉、撤诉或少额支持仅触发重新评估，不自动等于申请保全错误",
        )
        if outcome.get("legal_and_evidence_basis_reassessed") is False:
            add_unique(conditions, "完成基础诉讼法律与证据基础重新评估")
        if outcome.get("preservation_scope_reassessed") is False:
            add_unique(conditions, "根据案件结果变化立即复核并调减、换封或解除保全")

    object_identity = checks.get("object_identity")
    if not isinstance(object_identity, dict):
        add_unique(data_gaps, "wrongful_preservation_checks.object_identity必须是对象")
        object_identity = {}
    for field, label in {
        "ownership_evidence_complete": "保全对象权属证据完整性",
        "actual_object_matches_reviewed_object": "实际执行对象与审核对象一致性",
        "third_party_objection_received": "案外人异议状态",
        "execution_objection_received": "执行行为异议状态",
    }.items():
        if object_identity.get(field) is None:
            add_unique(data_gaps, f"缺少{label}：object_identity.{field}")
    if object_identity.get("confirmed_unrelated_third_party_property") is True:
        add_unique(hard_stops, "已确认保全对象属于无关案外人财产")
    if object_identity.get("third_party_objection_received") is True:
        add_unique(referrals, "已收到案外人权属异议，需专项审查保全对象与申请人注意义务")
    if object_identity.get("execution_objection_received") is True:
        add_unique(referrals, "已收到保全执行行为异议，需核对裁定和实际执行范围")
    if object_identity.get("actual_object_matches_reviewed_object") is False:
        add_unique(data_gaps, "实际执行对象与承保审核对象不一致，须补充裁定、回执和权属材料")

    release = checks.get("release_mitigation")
    if not isinstance(release, dict):
        add_unique(data_gaps, "wrongful_preservation_checks.release_mitigation必须是对象")
        release = {}
    trigger_event = str(release.get("trigger_event") or "")
    if not trigger_event:
        add_unique(data_gaps, "缺少解除保全触发事项核验：release_mitigation.trigger_event")
    elif trigger_event != "none" and trigger_event not in RELEASE_TRIGGER_EVENTS:
        add_unique(data_gaps, f"未知解除保全触发事项：{trigger_event}")
    elif trigger_event in RELEASE_TRIGGER_EVENTS:
        add_unique(referrals, f"已发生法定解除保全触发事项：{trigger_event}")
        if not release.get("trigger_date") or not release.get("known_date"):
            add_unique(data_gaps, "已触发解除事项但缺少触发日或知悉日")
        submitted = release.get("release_application_submitted")
        if submitted is False:
            add_unique(hard_stops, "法定解除保全事项已经发生，申请人未及时申请解除")
        elif submitted is None:
            add_unique(data_gaps, "已触发解除事项但缺少解除申请提交状态")
        elif not release.get("application_date"):
            add_unique(data_gaps, "已提交解除申请但缺少申请日期")

    conduct = checks.get("conduct_and_disclosure")
    if not isinstance(conduct, dict):
        add_unique(data_gaps, "wrongful_preservation_checks.conduct_and_disclosure必须是对象")
        conduct = {}
    for field, label in {
        "materials_authenticity_verified": "债权和证据真实性核验",
        "material_misrepresentation": "重大虚假陈述状态",
        "collusion_indicator": "恶意串通状态",
        "adverse_facts_disclosed": "重大不利事实披露状态",
    }.items():
        if conduct.get(field) is None:
            add_unique(data_gaps, f"缺少{label}：conduct_and_disclosure.{field}")
    if conduct.get("material_misrepresentation") is True:
        add_unique(hard_stops, "存在重大虚假陈述或伪造材料迹象")
    if conduct.get("collusion_indicator") is True:
        add_unique(hard_stops, "存在申请人与被申请人恶意串通迹象")
    if conduct.get("adverse_facts_disclosed") is False:
        add_unique(hard_stops, "申请人未披露重大不利事实")
    if conduct.get("materials_authenticity_verified") is False:
        add_unique(data_gaps, "债权和关键证据真实性尚未完成核验")

    damage_channels = checks.get("damage_channels")
    if not isinstance(damage_channels, list):
        add_unique(data_gaps, "wrongful_preservation_checks.damage_channels必须是数组")
        damage_channels = []
    if checks.get("damage_path_reviewed") is not True:
        add_unique(data_gaps, "尚未确认已完成损失路径核验：damage_path_reviewed")
    for index, channel in enumerate(damage_channels, start=1):
        if not isinstance(channel, dict):
            add_unique(data_gaps, f"damage_channels[{index}]必须是对象")
            continue
        if not channel.get("type"):
            add_unique(data_gaps, f"damage_channels[{index}]缺少type")

    monitoring_actions = [
        "跟踪诉前保全后三十日起诉/仲裁期限",
        "跟踪撤诉、驳回、调减、和解、清偿及关键证据变化",
        "跟踪案外人/执行异议、换封、反担保和自行处分请求",
        "触发法定事项后记录触发日、知悉日、申请日、裁定日和实际解除日",
        "错误保全索赔发生后立即通知理赔并跟踪诉讼进展与损失证据",
    ]

    return {
        "status": "ASSESSED",
        "amount_scope": {
            "status": amount_status,
            "net_supportable_amount": net_supportable,
            "requested_amount": requested_amount,
            "potential_excess_amount": excess_amount,
            "excess_ratio_of_requested_amount": excess_ratio,
            "monitoring_thresholds": {
                "max_ratio_of_requested_amount": max_excess_ratio,
                "max_absolute_amount": max_excess_amount,
                "logic": "AND",
                "boundary_inclusive": True,
            },
            "within_monitoring_tolerance": within_monitoring_tolerance,
            "threshold_breaches": threshold_breaches,
            "correction_status": correction_status or None,
        },
        "underlying_outcome": {
            "status": outcome_status or None,
            "decision_effect": "结果变化仅触发过错与保全范围复核，不自动认定保全错误",
        },
        "object_identity": {
            "third_party_objection_received": object_identity.get(
                "third_party_objection_received"
            ),
            "execution_objection_received": object_identity.get(
                "execution_objection_received"
            ),
            "actual_object_matches_reviewed_object": object_identity.get(
                "actual_object_matches_reviewed_object"
            ),
        },
        "release_mitigation": {
            "trigger_event": trigger_event or None,
            "release_application_submitted": release.get(
                "release_application_submitted"
            ),
        },
        "damage_channels": damage_channels,
        "monitoring_actions": monitoring_actions,
    }


def review(
    case: dict[str, Any],
    parameters: dict[str, Any],
    cause_catalog: dict[str, Any] | None = None,
) -> dict[str, Any]:
    base = case.get("base_dispute") or {}
    preservation = case.get("preservation") or {}
    applicant = case.get("applicant") or {}

    hard_stops: list[str] = []
    referrals: list[str] = []
    conditions: list[str] = []
    data_gaps: list[str] = []
    warnings: list[str] = []

    document_ingestion_assessment = assess_document_ingestion(
        case, data_gaps, referrals, warnings
    )

    if cause_catalog is None:
        cause_catalog = load_cause_catalog(DEFAULT_CAUSES_REFERENCE)
    cause_assessment, cause_gaps, cause_referrals, cause_warnings = (
        resolve_cause_of_action(case, cause_catalog)
    )
    for item in cause_gaps:
        add_unique(data_gaps, item)
    for item in cause_referrals:
        add_unique(referrals, item)
    for item in cause_warnings:
        add_unique(warnings, item)

    cause_route = cause_assessment["underwriting_effect"]["risk_route"]
    if cause_route in {
        "specialist_review",
        "noncontentious_route",
        "special_litigation_route",
    }:
        add_unique(
            referrals,
            "标准案由触发专项程序或专业案型审查："
            f"{cause_assessment.get('standard_name')}",
        )

    required_paths = {
        "base_dispute.type": base.get("type"),
        "base_dispute.claim_amount": base.get("claim_amount"),
        "base_dispute.evidence_strength": base.get("evidence_strength"),
        "base_dispute.standing": base.get("standing"),
        "base_dispute.jurisdiction": base.get("jurisdiction"),
        "base_dispute.limitation": base.get("limitation"),
        "preservation.requested_amount": preservation.get("requested_amount"),
        "preservation.objects": preservation.get("objects"),
    }
    for path, value in required_paths.items():
        if value is None or value == "" or value == []:
            add_unique(data_gaps, f"缺少核心字段：{path}")

    claim_amount = get_number(base.get("claim_amount"))
    requested_amount = get_number(preservation.get("requested_amount"))

    wrongful_preservation_assessment = assess_wrongful_preservation_checks(
        case,
        preservation,
        requested_amount,
        parameters,
        hard_stops,
        referrals,
        conditions,
        data_gaps,
        warnings,
    )

    company_business_and_treaty_assessment = assess_company_business_and_treaty(
        case,
        cause_assessment,
        wrongful_preservation_assessment,
        requested_amount,
        parameters,
    )

    if applicant.get("fraud_or_collusion_indicator") is True:
        add_unique(hard_stops, "存在欺诈、伪造债权或恶意串通迹象")
    if base.get("adverse_facts_disclosed") is False:
        add_unique(hard_stops, "申请人拒绝或未披露重大不利事实")
    if base.get("standing") == "defective":
        add_unique(hard_stops, "已知申请人主体明显不适格且未见可补正方案")
    elif base.get("standing") == "disputed":
        add_unique(referrals, "主体资格存在实质争议，需专项法律审查")
    if base.get("jurisdiction") == "defective":
        add_unique(referrals, "管辖依据明显不足，需补正或取得专项法律意见")
    elif base.get("jurisdiction") == "disputed":
        add_unique(referrals, "存在管辖争议及保全移送/持续风险")
    if base.get("limitation") == "expired":
        add_unique(hard_stops, "诉讼时效已明确届满且无中止、中断或重新确认依据")
    elif base.get("limitation") == "possibly_expired":
        add_unique(referrals, "诉讼时效可能届满，需重建完整时效链")
    if base.get("evidence_strength") == "weak":
        add_unique(referrals, "基础诉讼关键证据较弱")

    if preservation.get("disguised_conduct_preservation") is True:
        add_unique(hard_stops, "名为财产保全、实为阻止生产销售出口等行为")
    if preservation.get("replacement_unreasonably_refused") is True:
        add_unique(hard_stops, "申请人无合理理由拒绝充分有效的换封或反担保")
    if preservation.get("necessity_evidence") in {"none", "weak"}:
        add_unique(conditions, "补充判决难以执行或其他损害的具体保全必要性证据")

    objects = preservation.get("objects") or []
    for index, obj in enumerate(objects, start=1):
        if not isinstance(obj, dict):
            add_unique(data_gaps, f"preservation.objects[{index}] 不是对象")
            continue
        obj_type = obj.get("type")
        ownership = obj.get("ownership")
        if not obj_type:
            add_unique(data_gaps, f"缺少保全标的{index}的类型")
        if ownership == "third_party":
            add_unique(hard_stops, f"保全标的{index}明确属于无关案外人")
        elif ownership in {"uncertain", "co_owned"}:
            add_unique(referrals, f"保全标的{index}权属为{ownership}，需专项核查")
        if obj_type in HIGH_SEVERITY_ASSETS:
            add_unique(referrals, f"高严重度保全标的：{obj_type}")
        if obj_type == "bank_account":
            if obj.get("special_account") is True:
                add_unique(hard_stops, "拟冻结工资、税款、监管或其他专用账户")
            if obj.get("basic_operating_account") is True:
                add_unique(referrals, "拟冻结基本经营账户，存在经营中断和融资利差风险")
                add_unique(conditions, "优先改为限额冻结一般账户或其他低损害财产")
            if obj.get("all_accounts_requested") is True:
                add_unique(hard_stops, "拟无差别冻结被申请人全部账户")

    dispute_type = base.get("type")
    if dispute_type in SPECIAL_DISPUTES:
        add_unique(referrals, f"高复杂度基础案型：{dispute_type}")
    if case.get("stage") == "arbitration":
        add_unique(referrals, "仲裁保全需核对仲裁协议、保全移送法院和程序衔接")

    prior_claims = get_number(applicant.get("prior_preservation_error_claims"))
    if prior_claims is not None and prior_claims > 0:
        add_unique(referrals, "申请人存在既往保全错误索赔记录")
    if applicant.get("repeat_litigation_pattern") is True:
        add_unique(referrals, "存在重复或策略性诉讼模式")
    if applicant.get("related_party_transaction") is True:
        add_unique(referrals, "基础交易涉及关联方，需强化真实性和串通风险核查")

    if data_gaps:
        result = "PENDING_DOCUMENTS"
    elif hard_stops:
        result = "DECLINE"
    elif referrals:
        result = "REFER"
    elif conditions:
        result = "CONDITIONAL"
    else:
        result = "NO_AUTOMATIC_OBJECTION"

    return {
        "case_id": case.get("case_id"),
        "screening_result": result,
        "document_ingestion_assessment": document_ingestion_assessment,
        "cause_of_action_assessment": cause_assessment,
        "company_business_and_treaty_assessment": company_business_and_treaty_assessment,
        "wrongful_preservation_risk_assessment": wrongful_preservation_assessment,
        "hard_stops": hard_stops,
        "referrals": referrals,
        "conditions": conditions,
        "data_gaps": data_gaps,
        "warnings": warnings,
        "amounts": {
            "claim_amount": claim_amount,
            "requested_amount": requested_amount,
        },
        "disclaimer": (
            "结构化筛查不替代核保人法律判断；REFER不是拒保，"
            "NO_AUTOMATIC_OBJECTION也不是自动承保。"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_json", type=Path)
    parser.add_argument("--parameters", type=Path, required=True)
    parser.add_argument(
        "--causes-reference",
        type=Path,
        default=DEFAULT_CAUSES_REFERENCE,
        help="现行民事案件案由Markdown清单",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        case = load_json(args.case_json)
        parameters = load_json(args.parameters)
        cause_catalog = load_cause_catalog(args.causes_reference)
        result = review(case, parameters, cause_catalog)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
