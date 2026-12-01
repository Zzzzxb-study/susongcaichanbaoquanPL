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
    "presale_or_sold_real_estate",
    "controlling_equity",
}

STATUTORY_PROHIBITED_SUBTYPES = {
    "living_necessities": "被申请人及其所扶养和抚育家属生活必需物品和费用（法〔2024〕42号第15条）",
    "migrant_worker_wage_account": "农民工工资专用账户资金或工资保证金（法〔2024〕42号第15条）",
    "deposit_reserve_account": "金融机构交存人民银行的存款准备金和备付金（法〔2024〕42号第15条）",
    "trust_property_account": "信托财产人民币专用存款账户（法〔2024〕42号第15条）",
    "social_security_fund_account": "社会保险基金账户（法〔2024〕42号第15条）",
    "trading_or_lc_margin_account": "证券期货交易保证金或信用证、独立保函保证金（法〔2024〕42号第15条）",
    "union_or_association_fund_account": "工会等社团组织专项经费（法〔2024〕42号第15条）",
    "public_welfare_facility": "非营利教育、医疗、养老等公益设施（法〔2024〕42号第15条）",
    "emergency_or_rescue_property": "防控、应急、救援等任务财产（法〔2024〕42号第15条）",
    "party_or_union_fund_account": "工会等社团组织专项经费或相关法定限制账户",
    "disaster_relief_fund": "防控应急救援或专项救济资金",
    "treasury_fund": "法定限制保全的财政或国库资金",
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

ADVERSE_OUTCOME_STATUSES = {
    "partially_rejected",
    "materially_reduced",
    "fully_rejected",
    "withdrawn",
    "not_accepted",
    "settled_or_paid",
    "key_evidence_adverse",
    "right_invalidated_or_negated",
}

RELEASE_TRIGGER_EVENTS = {
    "pretrial_not_filed_within_30_days",
    "arbitration_not_accepted_or_withdrawn",
    "arbitration_claim_rejected",
    "court_not_accepted_or_withdrawn",
    "effective_judgment_rejected_claim",
    "other_legal_release_event",
}

REPORT_CONCLUSION_CN = {
    "OUT_OF_PRODUCT_SCOPE": "超出产品边界，退出本产品路径",
    "PENDING_DOCUMENTS": "证据不足，待补件",
    "HIGH_RISK": "存在重大风险",
    "SPECIALIST_REVIEW": "需专项复核",
    "MITIGATION_NEEDED": "风险需缓释",
    "NO_MATERIAL_RISK_IDENTIFIED": "暂未发现重大风险",
}

REPORT_TOKEN_CN = {
    "cause_of_action.raw_text": "基础案件案由",
    "coa_id": "标准案由编号",
    "base_dispute.type": "基础案件类型",
    "base_dispute.claim_amount": "诉讼请求金额",
    "base_dispute.evidence_strength": "基础债权证据强度",
    "base_dispute.standing": "主体资格",
    "base_dispute.jurisdiction": "管辖依据",
    "base_dispute.limitation": "诉讼时效",
    "preservation.requested_amount": "请求保全金额",
    "preservation.objects": "拟保全财产清单",
    "wrongful_preservation_checks.amount_scope": "保全金额与范围核验",
    "wrongful_preservation_checks.underlying_outcome": "基础诉讼结果变化核验",
    "wrongful_preservation_checks.object_identity": "保全对象权属核验",
    "wrongful_preservation_checks.release_mitigation": "解除保全与减损核验",
    "wrongful_preservation_checks.conduct_and_disclosure": "真实性与不利事实披露核验",
    "wrongful_preservation_checks.damage_channels": "损失路径核验",
    "wrongful_preservation_checks": "申请保全错误专项核验",
    "amount_scope.net_supportable_amount": "审慎可支持债权净额",
    "underlying_outcome.status": "基础诉讼结果状态",
    "release_mitigation.trigger_event": "解除保全触发事项",
    "release_mitigation.timeliness_assessment": "解除申请及时性判断",
    "damage_path_reviewed": "损失路径核验状态",
    "decision_evidence": "结论证据定位",
    "finding_id": "发现编号",
    "source_file": "来源材料",
    "page_or_paragraph": "页码或段落",
    "calculation_verified": "金额计算核验状态",
    "third_party_correction_status": "案外人财产纠正状态",
    "correction_status": "纠正状态",
    "fully_rejected": "诉讼请求全部被驳回",
    "partially_rejected": "诉讼请求部分被驳回",
    "materially_reduced": "诉讼请求被大幅调减",
    "withdrawn": "撤诉",
    "not_accepted": "未获受理",
    "settled_or_paid": "和解或已清偿",
    "key_evidence_adverse": "关键证据出现不利变化",
    "right_invalidated_or_negated": "权利基础已被生效裁判或行政决定否定",
    "bank_account": "银行账户",
    "real_estate": "不动产",
    "presale_or_sold_real_estate": "预售或已售商品房",
    "controlling_equity": "涉及控制权或在谈交易股权",
    "listed_securities": "上市证券",
    "perishable_goods": "易腐货物",
    "bulk_commodity": "大宗商品",
    "ship": "船舶",
    "intangible_asset": "无形资产",
    "export_custom_goods": "出口定制货物",
    "migrant_worker_wage_account": "农民工工资专用账户",
    "social_security_fund_account": "社会保险基金账户",
    "deposit_reserve_account": "存款准备金或备付金账户",
    "party_or_union_fund_account": "党费或工会经费账户",
    "public_welfare_facility": "非营利公益设施",
    "disaster_relief_fund": "救灾专项资金",
    "treasury_fund": "财政或国库资金",
    "co_owned": "共有",
    "third_party": "案外人所有",
    "uncertain": "权属不明",
    "living_necessities": "生活必需物品和费用",
    "trust_property_account": "信托财产人民币专用存款账户",
    "trading_or_lc_margin_account": "交易或信用证独立保函保证金账户",
    "union_or_association_fund_account": "工会等社团组织专项经费账户",
    "emergency_or_rescue_property": "防控应急救援任务财产",
    "ipo_or_listed": "上市或拟上市",
    "financing_or_bidding": "融资或招投标关键期",
    "single_account_dependent": "依赖单一账户经营",
    "real_estate_developer": "房地产开发企业",
    "not_found": "未发现",
    "present": "已发现",
    "pending_verification": "待核实",
    "defendant_in_bankruptcy": "被申请人破产状态",
    "guarantee_or_exclusion_period": "保证期间或除斥期间",
    "existing_security_covers_claim": "既有担保覆盖状态",
    "merits_grade": "基础案件定性评级",
    "veto_screening": "否决情形核验",
}

VETO_ITEM_CN = {
    "product_boundary_exit": "超出产品边界（解封担保/执行担保/纯行为保全/证据保全）",
    "fraud_or_collusion": "虚假诉讼或恶意串通",
    "forged_or_false_evidence": "关键证据伪造或重大不实披露",
    "invalidated_or_expired_right": "权利基础已被生效否定或时效期间届满",
    "defendant_in_bankruptcy": "被申请人已进入破产程序",
    "unrelated_third_party_property": "错封无关案外人财产且未纠正",
    "statutory_prohibited_property": "命中依法不得保全财产且未纠正",
    "disguised_conduct_or_refused_mitigation": "伪装行为保全或无理拒绝换封解封",
    "right_invalidated_or_repeat": "权利基础已被否定或同类败诉重复保全",
    "limitation_expired": "诉讼时效已届满且无中止中断依据",
    "disguised_conduct_preservation": "伪装行为保全",
    "gross_excess_refusal_to_reduce": "明知严重超额且拒不缩减",
    "disclosure_or_compliance_refusal": "拒绝披露重大不利事实或拒绝合规留痕",
    "indiscriminate_account_freeze": "无差别冻结全部银行账户",
    "standing_fatal_defect": "主体明显不适格且无可补正方案",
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
            "decision_effect": "案由未识别，需核对基础法律关系与诉讼请求",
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
        "decision_effect": "案由用于确定核查重点，个案风险以具体事实和证据为依据",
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


def report_text_cn(value: Any) -> str:
    """Convert internal paths and enum values into concise Chinese report text."""
    text_value = str(value or "").strip()
    for token, label in sorted(
        REPORT_TOKEN_CN.items(), key=lambda item: len(item[0]), reverse=True
    ):
        text_value = text_value.replace(token, label)
    for token, label in {
        "OCR": "材料解析",
        "WARN": "警告",
        "FAIL": "未通过",
        "PASS": "通过",
        "type": "类型",
        "status": "状态",
    }.items():
        text_value = text_value.replace(token, label)
    text_value = re.sub(
        r"[A-Za-z][A-Za-z0-9_.\[\]-]*",
        "相关核验项",
        text_value,
    )
    text_value = re.sub(r"(相关核验项[、：；，\s]*){2,}", "相关核验项：", text_value)
    return text_value.strip(" ：；，")


def amount_text_cn(value: float | None) -> str:
    if value is None:
        return "待核实"
    return f"{value:,.2f}元"


def missing_material_cn(message: str, index: int) -> dict[str, Any]:
    original = str(message or "")
    rules = [
        (
            ("案由", "cause_of_action", "coa_id"),
            "起诉状、诉讼请求及基础法律关系说明",
            "无法确定标准案由及对应审核重点",
            "申请人或业务端",
        ),
        (
            ("审慎可支持债权净额", "请求保全金额", "claim_amount", "amount_scope"),
            "保全金额计算表及付款、抵扣、结算依据",
            "无法判断请求保全金额与可支持债权是否匹配",
            "申请人",
        ),
        (
            ("保全标的", "权属", "执行对象", "preservation.objects", "object_identity"),
            "拟保全财产清单、权属证明及执行材料",
            "无法判断是否涉及案外人财产或依法不得保全财产",
            "申请人",
        ),
        (
            ("解除", "release_mitigation"),
            "解除保全触发、知悉、申请及实际解除时间材料",
            "无法判断是否存在拒不解除或迟延减损",
            "申请人或代理人",
        ),
        (
            ("真实性", "关键证据", "evidence_strength", "conduct_and_disclosure"),
            "基础债权关键证据原件及真实性核验材料",
            "无法判断基础权利依据及申请保全的合理性",
            "申请人",
        ),
        (
            ("主体", "standing"),
            "申请人与被申请人主体资格及授权材料",
            "无法确认诉讼主体是否适格",
            "申请人或业务端",
        ),
        (
            ("管辖", "jurisdiction"),
            "管辖依据、协议及案件受理信息",
            "无法确认受理法院及保全程序依据",
            "申请人或代理人",
        ),
        (
            ("时效", "limitation"),
            "诉讼时效起算、中断、中止及重新确认材料",
            "无法排除诉讼时效风险",
            "申请人",
        ),
        (
            ("OCR", "document_ingestion", "解析"),
            "解析失败材料的清晰原件或可识别版本",
            "无法核对关键事实和金额",
            "业务端",
        ),
        (
            ("decision_evidence", "证据锚点", "证据定位"),
            "关键结论对应的原件名称、页码或段落",
            "无法形成可追溯的最终审核报告",
            "审核人员",
        ),
    ]
    for keywords, material, impact, owner in rules:
        if any(keyword in original for keyword in keywords):
            return {
                "序号": index,
                "缺失材料或信息": material,
                "补充责任方": owner,
                "缺失影响": impact,
            }
    return {
        "序号": index,
        "缺失材料或信息": report_text_cn(original),
        "补充责任方": "申请人或业务端",
        "缺失影响": "无法完成相关风险判断",
    }


def evidence_items_cn(entries: list[Any]) -> list[str]:
    results: list[str] = []
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            continue
        source = Path(str(entry.get("source_file") or "")).stem.strip()
        if not source or re.search(r"[A-Za-z]", source):
            source = f"第{index}项来源材料"
        page = report_text_cn(entry.get("page_or_paragraph"))
        note = report_text_cn(entry.get("note"))
        item = source
        if page:
            item += f"，{page}"
        if note:
            item += f"：{note}"
        if item not in results:
            results.append(item)
    return results


def risk_reason_cn(reason: str) -> tuple[str, str]:
    """Return a concise risk title and explain how the risk arises."""
    rules = [
        (
            ("诉讼时效",),
            "基础债权时效风险已经实质化",
            "时效抗辩可能影响基础请求获支持的范围，应结合材料复核申请保全的依据。",
        ),
        (
            ("案外人",),
            "保全对象错误且拒绝纠正",
            "无关案外人的财产受限可能引发权属异议及损害赔偿争议。",
        ),
        (
            ("依法不得保全", "专用账户", "全部账户"),
            "保全范围明显不当且拒绝纠正",
            "应核对财产的法定限制、资金用途和冻结范围，并研判持续限制可能造成的损害。",
        ),
        (
            ("解除保全", "迟延"),
            "解除或减损义务已触发但未及时履行",
            "解除事由出现后拒绝申请解除或无正当理由迟延，会持续扩大被保全人损失。",
        ),
        (
            ("换封", "反担保"),
            "无合理理由拒绝有效换封或反担保",
            "在存在充分有效替代担保时拒绝合理换封，可能不当扩大损失。",
        ),
        (
            ("欺诈", "伪造", "虚假", "串通", "重大不利事实"),
            "债权材料或案件事实存在真实性风险",
            "欺诈、伪造、恶意串通或重大不实披露破坏基础债权与保全申请的可信基础。",
        ),
        (
            ("主体明显不适格",),
            "基础诉讼主体资格存在不可补正缺陷",
            "申请人主体明显不适格且无可补正方案，基础诉讼及保全申请缺乏适格基础。",
        ),
        (
            ("实为阻止生产销售出口",),
            "申请目的超出正常财产保全边界",
            "以财产保全名义实质限制生产、销售或出口，不属于正常财产保全风险。",
        ),
        (
            ("权利基础已被生效", "同类诉请已生效败诉"),
            "权利基础已被生效裁判或决定否定",
            "基础权利已被否定或同类诉请已生效败诉仍继续申请或维持保全，主观过错风险极高。",
        ),
        (
            ("破产",),
            "被申请人已进入破产程序",
            "依据企业破产法规定，人民法院受理破产申请后有关债务人财产的保全措施应当解除，继续申请保全存在明显程序冲突与错误风险。",
        ),
        (
            ("保证期间", "除斥期间"),
            "保证期间或除斥期间已明确届满",
            "保证期间或除斥期间届满将导致对应担保责任或形成权丧失，以此为据申请财产保全过错风险极高。",
        ),
        (
            ("否决情形已确认存在",),
            "触发核验否决情形",
            "核验确认存在重大否决事项，构成高概率错误保全风险。",
        ),
    ]
    for keywords, title, basis in rules:
        if any(keyword in reason for keyword in keywords):
            return title, basis
    return "重大风险信号", "结合基础请求、保全行为、损害与因果关系复核其影响。"


def build_chinese_report(
    result: str,
    cause_assessment: dict[str, Any],
    wrongful_assessment: dict[str, Any],
    requested_amount: float | None,
    claim_amount: float | None,
    stage: str,
    review_route: str,
    evidence_status: str,
    hard_stops: list[str],
    referrals: list[str],
    conditions: list[str],
    data_gaps: list[str],
    warnings: list[str],
    decision_evidence: list[Any],
) -> dict[str, Any]:
    """Build the only object permitted to feed the human-readable report."""
    conclusion = REPORT_CONCLUSION_CN[result]
    if result == "OUT_OF_PRODUCT_SCOPE":
        conclusion_reason = "本案件属于解封担保、执行担保、纯行为保全担保或证据保全担保，超出诉讼财产保全责任保险承保范畴。"
        handling = "退出本产品路径，不按诉责险出具风险结论；确有业务需求的转保证保险或专项担保产品另行审批。"
    elif result == "HIGH_RISK":
        conclusion_reason = f"现有输入显示{len(hard_stops)}项重大风险，具体依据见风险清单。"
        handling = "复核重大风险的原件依据，并核实能否纠正及已产生的损害。"
    elif result == "PENDING_DOCUMENTS":
        conclusion_reason = "现有材料不足以完成案件风险判断。"
        handling = "按补件清单逐项补齐并核验后重新审核。"
    elif result == "SPECIALIST_REVIEW":
        conclusion_reason = "现有材料涉及需进一步核实的专项风险。"
        handling = "按专项复核事项核对争议事实与证据。"
    elif result == "MITIGATION_NEEDED":
        conclusion_reason = f"现有材料显示{len(conditions)}项可采取措施的风险。"
        handling = "核查缓释措施的可行性、落实情况和剩余风险。"
    else:
        conclusion_reason = "在已审核的材料和事项中暂未发现重大风险。"
        handling = "跟踪重要提示，案情或保全范围变化后重新评估。"

    evidence = evidence_items_cn(decision_evidence)
    material_risks: list[dict[str, Any]] = []
    for index, reason in enumerate(hard_stops, start=1):
        title, risk_basis = risk_reason_cn(reason)
        material_risks.append(
            {
                "序号": index,
                "风险事项": title,
                "事实线索": report_text_cn(reason),
                "风险成因": risk_basis,
            }
        )

    supplements: list[dict[str, Any]] = []
    seen_materials: set[str] = set()
    for gap in data_gaps:
        item = missing_material_cn(gap, len(supplements) + 1)
        material = str(item["缺失材料或信息"])
        if material in seen_materials:
            continue
        seen_materials.add(material)
        item["序号"] = len(supplements) + 1
        supplements.append(item)

    amount_scope = wrongful_assessment.get("amount_scope") or {}
    is_excess = amount_scope.get("is_potential_excess")
    if is_excess is True:
        excess_ratio = get_number(amount_scope.get("excess_ratio_of_requested_amount"))
        ratio_text = f"{excess_ratio:.2%}" if excess_ratio is not None else "待核实"
        excess_text = (
            f"是，疑似超额{amount_text_cn(get_number(amount_scope.get('potential_excess_amount')))}，"
            f"占请求保全金额{ratio_text}"
        )
    elif is_excess is False:
        excess_text = "否"
    else:
        excess_text = "待核实"
    support_ratio_val = get_number(amount_scope.get("support_ratio"))
    support_ratio_text = f"{support_ratio_val:.2%}" if support_ratio_val is not None else "待核实"

    stage_cn = {
        "litigation": "诉讼",
        "pre_litigation": "诉前",
        "arbitration": "仲裁保全",
        "renewal": "续封或续保",
    }.get(str(stage or ""), report_text_cn(stage) or "待核实")
    route_cn = {
        "SPECIALIST_REVIEW_REQUIRED": "专项复核",
        "STANDARD_REVIEW": "标准审核",
    }.get(str(review_route or ""), "待判断")
    evidence_cn = {
        "COMPLETE": "完整",
        "INCOMPLETE": "不完整",
    }.get(str(evidence_status or ""), "待判断")
    important_notes = [
        report_text_cn(item)
        for item in list(dict.fromkeys(referrals + warnings))[:5]
    ]
    condition_items = [
        {"序号": index, "建议措施": report_text_cn(item)}
        for index, item in enumerate(conditions, start=1)
    ]

    return {
        "核心结论": conclusion,
        "结论说明": conclusion_reason,
        "处理要求": handling,
        "案件概要": {
            "标准案由": report_text_cn(cause_assessment.get("standard_name")) or "待核实",
            "诉讼请求金额": amount_text_cn(claim_amount),
            "请求保全金额": amount_text_cn(requested_amount),
            "证据支持比例": support_ratio_text,
            "疑似超额": excess_text,
            "程序阶段": stage_cn,
            "审核路径": route_cn,
            "证据状态": evidence_cn,
        },
        "补件清单": supplements,
        "重大风险": material_risks,
        "专项复核事项": [report_text_cn(item) for item in referrals],
        "风险缓释建议": condition_items,
        "重要提示": important_notes,
        "主要依据": evidence[:8],
        "报告限制": "正式报告只显示与本次结论直接相关的内容，不展示内部技术字段和英文状态码。",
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
    if net_supportable is None:
        add_unique(data_gaps, "缺少审慎可支持债权净额：amount_scope.net_supportable_amount")
    if calculation_verified is not True:
        add_unique(data_gaps, "可支持债权净额尚未逐项核验或缺少核验状态")

    excess_amount: float | None = None
    excess_ratio: float | None = None
    support_ratio: float | None = None
    amount_status = "NOT_ASSESSED"
    if requested_amount is not None and net_supportable is not None:
        if requested_amount > 0:
            support_ratio = round(min(net_supportable / requested_amount, 1.0), 8)
        excess_amount = round(max(requested_amount - net_supportable, 0), 2)
        if excess_amount > 0:
            excess_ratio = (
                round(excess_amount / requested_amount, 8)
                if requested_amount > 0
                else None
            )
            amount_status = "POTENTIAL_EXCESS_IDENTIFIED"
            ratio_text = (
                f"{excess_ratio:.2%}" if excess_ratio is not None else "无法计算"
            )
            add_unique(
                warnings,
                "识别到疑似超额保全："
                f"超额{excess_amount:.2f}元，占请求保全金额{ratio_text}。"
                "该结果仅作事实提示，不按固定比例或绝对金额阈值自动触发"
                "案件风险等级变化。",
            )
        else:
            amount_status = "NO_EXCESS_IDENTIFIED"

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
        if outcome_status == "right_invalidated_or_negated" and (
            str(outcome.get("correction_status") or "") in {"refused", "implemented_uncorrected"}
            or outcome.get("preservation_scope_reassessed") is False
        ):
            add_unique(hard_stops, "权利基础已被生效裁判或行政决定否定且未纠正保全范围")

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
    third_party_correction_status = str(
        object_identity.get("third_party_correction_status") or ""
    )
    if object_identity.get("confirmed_unrelated_third_party_property") is True:
        if third_party_correction_status in {"refused", "implemented_uncorrected"}:
            add_unique(hard_stops, "已确认保全对象属于无关案外人财产且未纠正")
        elif third_party_correction_status == "removed_or_replaced":
            add_unique(warnings, "曾识别无关案外人财产，现已移除或更换，须留存纠正证据")
        else:
            add_unique(referrals, "已识别无关案外人财产，须专项核实能否纠正")
            add_unique(conditions, "核实移除或更换无关案外人财产的可行性并留存纠正证据")
            if not third_party_correction_status:
                add_unique(
                    data_gaps,
                    "已识别无关案外人财产但缺少object_identity.third_party_correction_status",
                )
    if object_identity.get("third_party_objection_received") is True:
        add_unique(referrals, "已收到案外人权属异议，需专项审查保全对象与申请人注意义务")
    if object_identity.get("execution_objection_received") is True:
        add_unique(referrals, "已收到保全执行行为异议，需核对裁定和实际执行范围")
    if object_identity.get("actual_object_matches_reviewed_object") is False:
        add_unique(data_gaps, "实际执行对象与拟保全对象不一致，须补充裁定、回执和权属材料")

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
        timeliness_assessment = str(release.get("timeliness_assessment") or "")
        if submitted is None:
            add_unique(data_gaps, "已触发解除事项但缺少解除申请提交状态")
        elif submitted is True and not release.get("application_date"):
            add_unique(data_gaps, "已提交解除申请但缺少申请日期")
        if not timeliness_assessment:
            add_unique(data_gaps, "已触发解除事项但缺少release_mitigation.timeliness_assessment")
        elif timeliness_assessment in {"refused", "unjustified_delay"}:
            add_unique(hard_stops, "解除保全义务已触发且申请人拒绝申请或存在无正当理由的迟延")
        elif timeliness_assessment in {"not_due", "delay_with_justification"}:
            add_unique(
                warnings,
                "解除申请尚未提交或存在迟延，但现有信息不足以自动认定拒不减损，须持续跟踪",
            )
        elif timeliness_assessment != "timely_submitted":
            add_unique(data_gaps, f"未知解除申请及时性状态：{timeliness_assessment}")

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
        add_unique(referrals, "存在申请人与被申请人恶意串通迹象，需核验原件及交易背景")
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

    veto_screening = checks.get("veto_screening")
    veto_summary: dict[str, str] = {}
    if isinstance(veto_screening, dict):
        for veto_key, veto_val in veto_screening.items():
            status_str = str(veto_val or "").strip()
            label = VETO_ITEM_CN.get(str(veto_key), report_text_cn(veto_key))
            if status_str == "present":
                veto_summary[label] = "已发现"
                add_unique(hard_stops, f"否决情形已确认存在：{label}")
            elif status_str == "pending_verification":
                veto_summary[label] = "待核实"
                add_unique(referrals, f"存在待核实的重大否决情形（{label}），核查完成前不得得出无重大风险结论")
            elif status_str == "not_found":
                veto_summary[label] = "未发现"
            elif status_str:
                add_unique(data_gaps, f"未知否决情形核验状态：{veto_key}")

    monitoring_actions = [
        "跟踪诉前保全后三十日起诉/仲裁期限",
        "跟踪撤诉、驳回、调减、和解、清偿及关键证据变化",
        "跟踪案外人/执行异议、换封、反担保和自行处分请求",
        "触发法定事项后记录触发日、知悉日、申请日、裁定日和实际解除日",
        "发生错误保全争议后跟踪程序进展，留存损害和因果关系证据",
    ]

    return {
        "status": "ASSESSED",
        "amount_scope": {
            "status": amount_status,
            "net_supportable_amount": net_supportable,
            "requested_amount": requested_amount,
            "support_ratio": support_ratio,
            "potential_excess_amount": excess_amount,
            "excess_ratio_of_requested_amount": excess_ratio,
            "is_potential_excess": excess_amount > 0 if excess_amount is not None else None,
            "correction_status": correction_status or None,
            "decision_effect": (
                "仅提示是否疑似超额、证据支持比例、超额金额及超额比例；"
                "是否构成超范围保全须结合案情与证据判断"
            ),
        },
        "veto_check_summary": veto_summary,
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
            "third_party_correction_status": third_party_correction_status or None,
        },
        "release_mitigation": {
            "trigger_event": trigger_event or None,
            "release_application_submitted": release.get(
                "release_application_submitted"
            ),
            "trigger_date": release.get("trigger_date"),
            "known_date": release.get("known_date"),
            "application_date": release.get("application_date"),
            "timeliness_assessment": release.get("timeliness_assessment"),
        },
        "damage_channels": damage_channels,
        "monitoring_actions": monitoring_actions,
    }


def review(
    case: dict[str, Any],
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
        hard_stops,
        referrals,
        conditions,
        data_gaps,
        warnings,
    )

    if applicant.get("fraud_or_collusion_indicator") is True:
        add_unique(referrals, "存在欺诈、伪造债权或恶意串通迹象，需核验原件及交易背景")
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
    guarantee_period = str(base.get("guarantee_or_exclusion_period") or "")
    if guarantee_period == "expired":
        add_unique(hard_stops, "保证期间或除斥期间已明确届满，对应担保或撤销等权利基础已丧失")
    elif guarantee_period == "possibly_expired":
        add_unique(referrals, "保证期间或除斥期间可能届满，须核验担保合同及行权催告时间链")
    if base.get("defendant_in_bankruptcy") is True:
        add_unique(hard_stops, "被申请人已进入破产程序，依据企业破产法规定保全措施应当解除")
    merits_grade = str(base.get("merits_grade") or "").upper()
    if merits_grade == "D":
        add_unique(referrals, "基础案件定性评级为薄弱档，缺乏核心书证或请求权基础存疑")
        add_unique(conditions, "补充基础债权核心书证并重新核验请求权基础")
    elif merits_grade == "C":
        add_unique(referrals, "基础案件定性评级为争议较大档，关键事实依赖鉴定或法律定性不确定")
    if base.get("anticipated_defenses_reviewed") is False:
        add_unique(warnings, "尚未完成对被申请人最可能提出的二至三项核心抗辩的红队推演评估")
    if base.get("evidence_strength") == "weak":
        add_unique(referrals, "基础诉讼关键证据较弱")
    if base.get("prior_adverse_effective_ruling") is True:
        add_unique(hard_stops, "权利基础已被生效裁判、仲裁裁决或行政决定否定，或同类诉请已生效败诉仍申请保全")
    if base.get("ip_validity_adverse") is True:
        add_unique(referrals, "知识产权权利稳定性出现不利评价或进入无效程序，须专项复核并审慎评估保全范围")
        add_unique(conditions, "根据专利权评价报告或无效程序进展重审保全范围，不得盲目追加保全")
    if base.get("counterclaim_offset_deducted") is False:
        add_unique(referrals, "反诉或工程争议存在已知本诉责任额或抵扣项，尚未在保全金额中扣减")
        add_unique(conditions, "核验扣减本诉自身责任额及已确认抵扣后的审慎债权净额")
    if base.get("court_security_required") is False:
        add_unique(referrals, "基础案件属于依法可能免担保情形且未显示法院要求担保，须核实投保必要性")

    if preservation.get("disguised_conduct_preservation") is True:
        add_unique(hard_stops, "名为财产保全、实为阻止生产销售出口等行为")
    if preservation.get("replacement_unreasonably_refused") is True:
        add_unique(hard_stops, "申请人无合理理由拒绝充分有效的换封或反担保")
    if preservation.get("necessity_evidence") in {"none", "weak"}:
        add_unique(conditions, "补充判决难以执行或其他损害的具体保全必要性证据")
    if preservation.get("existing_security_covers_claim") is True:
        add_unique(referrals, "已有查封、抵押物或其他有效担保可覆盖债权，追加或另行保全的必要性存疑")
        add_unique(conditions, "说明已有查封或担保无法覆盖债权的具体原因，避免重复过度保全")
    operating_sensitivity = preservation.get("defendant_operating_sensitivity")
    if isinstance(operating_sensitivity, str) and operating_sensitivity.strip():
        operating_sensitivity = [operating_sensitivity.strip()]
    if isinstance(operating_sensitivity, list) and len(operating_sensitivity) > 0:
        labels = [report_text_cn(item) for item in operating_sensitivity if str(item).strip()]
        if labels:
            add_unique(referrals, "被申请人处于高经营敏感状态（" + "、".join(labels[:5]) + "），错误保全易放大交易或融资损失")
            add_unique(conditions, "结合被申请人经营敏感节点评估低损害替代财产或限额冻结方案")

    objects = preservation.get("objects") or []
    for index, obj in enumerate(objects, start=1):
        if not isinstance(obj, dict):
            add_unique(data_gaps, f"preservation.objects[{index}] 不是对象")
            continue
        obj_type = obj.get("type")
        ownership = obj.get("ownership")
        correction_status = str(obj.get("correction_status") or "")
        if not obj_type:
            add_unique(data_gaps, f"缺少保全标的{index}的类型")
        if ownership == "third_party":
            if correction_status in {"refused", "implemented_uncorrected"}:
                add_unique(hard_stops, f"保全标的{index}明确属于无关案外人且未纠正")
            elif correction_status == "removed_or_replaced":
                add_unique(warnings, f"保全标的{index}曾涉及案外人财产，现已移除或更换")
            else:
                add_unique(referrals, f"保全标的{index}涉及案外人财产，须核验可纠正状态")
                add_unique(conditions, f"核实移除或更换保全标的{index}的可行性并留存纠正证据")
                if not correction_status:
                    add_unique(data_gaps, f"保全标的{index}缺少correction_status")
        elif ownership in {"uncertain", "co_owned"}:
            add_unique(referrals, f"保全标的{index}权属为{ownership}，需专项核查")
        account_subtype = str(obj.get("account_subtype") or "")
        subtype_reason = STATUTORY_PROHIBITED_SUBTYPES.get(account_subtype) or STATUTORY_PROHIBITED_SUBTYPES.get(str(obj_type or ""))
        is_statutory_prohibited = (obj.get("statutory_prohibited") is True) or bool(subtype_reason)
        if is_statutory_prohibited:
            resolved_reason = obj.get("prohibited_reason") or subtype_reason
            if correction_status in {"refused", "implemented_uncorrected"}:
                add_unique(hard_stops, f"保全标的{index}属于依法不得保全财产且未纠正")
            elif correction_status == "removed_or_replaced":
                add_unique(warnings, f"保全标的{index}曾命中依法不得保全范围，现已移除或更换")
            else:
                add_unique(referrals, f"保全标的{index}命中依法不得保全范围（{resolved_reason or '待补具体依据'}），须专项核验并排除")
                add_unique(conditions, f"核实排除或更换依法不得保全的标的{index}并留存纠正证据")
            if not resolved_reason:
                add_unique(data_gaps, f"保全标的{index}缺少依法不得保全的具体依据")
        if obj_type in HIGH_SEVERITY_ASSETS:
            add_unique(referrals, f"高严重度保全标的：{obj_type}")
        if obj_type in {"real_estate", "presale_or_sold_real_estate"} and obj.get("active_sale_or_financing_pending") is True:
            add_unique(referrals, f"保全标的{index}存在在途销售、交割或融资节点，存在回款受阻及违约金放大风险")
            add_unique(conditions, "优先评估活封、非核心不动产替换或法院监督变现并提存价款方案")
        if obj_type == "bank_account":
            if obj.get("special_account") is True:
                if correction_status in {"refused", "implemented_uncorrected"}:
                    add_unique(hard_stops, "拟冻结工资、税款、监管或其他专用账户且拒绝纠正")
                else:
                    add_unique(referrals, "拟冻结工资、税款、监管或其他专用账户，须排除或更换")
                    add_unique(conditions, "核实排除或更换专用账户的可行性并留存纠正证据")
            if obj.get("basic_operating_account") is True:
                add_unique(referrals, "拟冻结基本经营账户，存在经营中断和融资利差风险")
                add_unique(conditions, "优先改为限额冻结一般账户或其他低损害财产")
            if obj.get("all_accounts_requested") is True:
                if correction_status in {"refused", "implemented_uncorrected"}:
                    add_unique(hard_stops, "拟无差别冻结被申请人全部账户且拒绝纠正")
                else:
                    add_unique(referrals, "拟无差别冻结全部账户，须改为明确账户及限额冻结")
                    add_unique(conditions, "核实限定冻结账户及金额的可行性并留存纠正证据")
            if obj.get("limit_frozen_specified") is False:
                add_unique(conditions, "明确银行账户限额冻结方案并核实替代低损害财产")

    duration_months = get_number(preservation.get("estimated_duration_months"))
    if duration_months is not None and duration_months >= 24:
        add_unique(warnings, "预计保全持续周期达到二十四个月及以上，资金占用与损失可能随时间累积放大，须设置阶段性复核节点")

    dispute_type = base.get("type")
    if dispute_type in SPECIAL_DISPUTES:
        add_unique(referrals, f"高复杂度基础案型：{dispute_type}")
    stage_val = case.get("stage")
    if stage_val == "arbitration":
        add_unique(referrals, "仲裁保全需核对仲裁协议、管辖法院及2026年修订仲裁法下的程序衔接")
    elif stage_val == "pre_litigation":
        add_unique(warnings, "诉前保全须严格跟踪采取保全措施后三十日内依法起诉或申请仲裁的法定期限")
        if preservation.get("pretrial_urgency_documented") is False:
            add_unique(conditions, "补充不立即诉前保全将导致合法权益难以弥补损害的紧急性事实依据")
    elif stage_val == "renewal":
        add_unique(referrals, "续封或续保案件不得沿用原审核结论，须结合最新诉讼进展与已持续期间重新评估")
        add_unique(conditions, "核查原保全期间是否出现案情恶化、清偿或换封请求并完成续封前重审")

    prior_claims = get_number(applicant.get("prior_preservation_error_claims"))
    if prior_claims is not None and prior_claims > 0:
        add_unique(referrals, "申请人存在既往保全错误索赔记录")
    if applicant.get("repeat_litigation_pattern") is True:
        add_unique(referrals, "存在重复或策略性诉讼模式")
    if applicant.get("related_party_transaction") is True:
        add_unique(referrals, "基础交易涉及关联方，需强化真实性和串通风险核查")

    decision_evidence = case.get("decision_evidence") or []
    if not isinstance(decision_evidence, list):
        add_unique(data_gaps, "decision_evidence必须是数组")
        decision_evidence = []
    for index, evidence in enumerate(decision_evidence, start=1):
        if not isinstance(evidence, dict):
            add_unique(data_gaps, f"decision_evidence[{index}]必须是对象")
            continue
        missing_anchor_fields = [
            field
            for field in ("finding_id", "source_file", "page_or_paragraph")
            if not evidence.get(field)
        ]
        if missing_anchor_fields:
            add_unique(
                data_gaps,
                f"decision_evidence[{index}]缺少证据锚点字段："
                + "、".join(missing_anchor_fields),
            )
    if hard_stops and not any(
        isinstance(entry, dict) and all(
            entry.get(field) for field in ("finding_id", "source_file", "page_or_paragraph")
        )
        for entry in decision_evidence
    ):
        add_unique(
            data_gaps,
            "存在重大风险线索但缺少decision_evidence证据锚点，须补充来源文件、页码或段落",
        )

    veto_screening_map = (
        case.get("wrongful_preservation_checks", {}).get("veto_screening", {})
        if isinstance(case.get("wrongful_preservation_checks"), dict)
        else {}
    )
    if not isinstance(veto_screening_map, dict):
        veto_screening_map = {}
    product_boundary_exit = veto_screening_map.get("product_boundary_exit") == "present"
    confirmed_veto_present = any(
        value == "present" for value in veto_screening_map.values()
    )

    if product_boundary_exit:
        result = "OUT_OF_PRODUCT_SCOPE"
    elif confirmed_veto_present:
        result = "HIGH_RISK"
    elif data_gaps:
        result = "PENDING_DOCUMENTS"
    elif hard_stops:
        result = "HIGH_RISK"
    elif referrals:
        result = "SPECIALIST_REVIEW"
    elif conditions:
        result = "MITIGATION_NEEDED"
    else:
        result = "NO_MATERIAL_RISK_IDENTIFIED"
    review_route = (
        "SPECIALIST_REVIEW_REQUIRED" if referrals else "STANDARD_REVIEW"
    )
    evidence_status = "INCOMPLETE" if data_gaps else "COMPLETE"
    if result == "HIGH_RISK":
        legal_risk_level = "HIGH"
    elif data_gaps:
        legal_risk_level = "PENDING"
    elif referrals:
        legal_risk_level = "HIGH"
    elif conditions:
        legal_risk_level = "MODERATE"
    else:
        legal_risk_level = "LOW"
    risk_analysis_complete = (
        not data_gaps
        and not referrals
    )

    merits_assessment = {
        "dispute_type": base.get("type"),
        "claim_amount": claim_amount,
        "merits_grade": merits_grade or None,
        "evidence_strength": base.get("evidence_strength"),
        "standing": base.get("standing"),
        "jurisdiction": base.get("jurisdiction"),
        "limitation": base.get("limitation"),
        "guarantee_or_exclusion_period": guarantee_period or None,
        "defendant_in_bankruptcy": base.get("defendant_in_bankruptcy"),
        "anticipated_defenses": base.get("anticipated_defenses") or [],
        "adverse_facts_disclosed": base.get("adverse_facts_disclosed"),
    }
    preservation_assessment = {
        "requested_amount": requested_amount,
        "necessity_evidence": preservation.get("necessity_evidence"),
        "existing_security_covers_claim": preservation.get("existing_security_covers_claim"),
        "defendant_operating_sensitivity": operating_sensitivity if isinstance(operating_sensitivity, list) else [],
        "asset_indivisible": preservation.get("asset_indivisible"),
        "objects": objects,
        "disguised_conduct_preservation": preservation.get(
            "disguised_conduct_preservation"
        ),
        "replacement_unreasonably_refused": preservation.get(
            "replacement_unreasonably_refused"
        ),
    }
    applicant_assessment = {
        "fraud_or_collusion_indicator": applicant.get(
            "fraud_or_collusion_indicator"
        ),
        "prior_preservation_error_claims": prior_claims,
        "repeat_litigation_pattern": applicant.get("repeat_litigation_pattern"),
        "related_party_transaction": applicant.get("related_party_transaction"),
    }
    liability_path = case.get("liability_path") or {}
    if not isinstance(liability_path, dict):
        liability_path = {}
    chinese_report = build_chinese_report(
        result,
        cause_assessment,
        wrongful_preservation_assessment,
        requested_amount,
        claim_amount,
        str(case.get("stage") or ""),
        review_route,
        evidence_status,
        hard_stops,
        referrals,
        conditions,
        data_gaps,
        warnings,
        decision_evidence,
    )

    return {
        "case_id": case.get("case_id"),
        "screening_result": result,
        "中文报告": chinese_report,
        "decision_dimensions": {
            "screening_result": result,
            "review_route": review_route,
            "evidence_status": evidence_status,
            "legal_risk_level": legal_risk_level,
            "risk_analysis_complete": risk_analysis_complete,
        },
        "document_ingestion_assessment": document_ingestion_assessment,
        "cause_of_action_assessment": cause_assessment,
        "wrongful_preservation_risk_assessment": wrongful_preservation_assessment,
        "merits_assessment": merits_assessment,
        "preservation_assessment": preservation_assessment,
        "applicant_assessment": applicant_assessment,
        "wrongful_preservation_liability_path": {
            "fault_status": liability_path.get("fault_status", "NOT_ASSESSED"),
            "loss_status": liability_path.get("loss_status", "NOT_ASSESSED"),
            "causation_status": liability_path.get(
                "causation_status", "NOT_ASSESSED"
            ),
            "decision_effect": (
                "记录保全行为、损害及其因果关系的核查状态"
            ),
        },
        "evidence_traceability": {
            "status": evidence_status,
            "entries": decision_evidence,
            "entry_count": len(decision_evidence),
            "required_fields": ["finding_id", "source_file", "page_or_paragraph"],
        },
        "material_risk_signals": hard_stops,
        "referrals": referrals,
        "mitigation_actions": conditions,
        "data_gaps": data_gaps,
        "warnings": warnings,
        "amounts": {
            "claim_amount": claim_amount,
            "requested_amount": requested_amount,
        },
        "analysis_scope": "基于本次提交的材料和已核查事项评估个案风险。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_json", type=Path)
    parser.add_argument(
        "--causes-reference",
        type=Path,
        default=DEFAULT_CAUSES_REFERENCE,
        help="现行民事案件案由Markdown清单",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--project-dir", type=Path)
    parser.add_argument("--version", default="v001")
    args = parser.parse_args()

    try:
        case = load_json(args.case_json)
        cause_catalog = load_cause_catalog(args.causes_reference)
        result = review(case, cause_catalog)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    project_dir = args.project_dir.resolve() if args.project_dir else None
    if project_dir is None:
        for folder in (args.case_json.resolve().parent, *args.case_json.resolve().parents):
            if (folder / "case-meta.json").is_file():
                project_dir = folder
                break
    output_path = args.output.resolve() if args.output else None
    version = args.version.lower()
    if project_dir is not None and not re.fullmatch(r"v\d{3}", version):
        print(json.dumps({"error": "审核版本必须符合vNNN"}, ensure_ascii=False), file=sys.stderr)
        return 2
    if output_path is None and project_dir is not None:
        output_path = project_dir / "04-审核报告" / f"review-result-{version}.json"
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
        return 0

    if project_dir is not None and output_path.is_relative_to(project_dir):
        from report_outputs import register_review_result

        try:
            register_review_result(
                project_dir / "case-meta.json",
                version,
                output_path,
                result["中文报告"]["核心结论"],
            )
        except (OSError, ValueError) as exc:
            print(f"审核结果已保存，案件元数据更新失败：{exc}", file=sys.stderr)
            return 2
    print(json.dumps({
        "status": "PASS",
        "output": str(output_path),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
