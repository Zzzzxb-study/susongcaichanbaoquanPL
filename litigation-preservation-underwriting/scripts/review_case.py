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

REPORT_CONCLUSION_CN = {
    "PENDING_DOCUMENTS": "补件后审",
    "DECLINE": "拒保",
    "CONDITIONAL": "条件承保",
    "NO_AUTOMATIC_OBJECTION": "建议承保",
}

REPORT_STATUS_CN = {
    "APPLICABLE": "适用",
    "EXCLUDED": "除外",
    "OUTSIDE_CAPACITY": "超过容量",
    "PENDING_INFORMATION": "待核实",
    "WITHIN_CAPACITY": "容量内",
    "SPECIALIST_REVIEW_REQUIRED": "专项复核",
    "STANDARD_REVIEW": "标准审核",
    "COMPLETE": "完整",
    "INCOMPLETE": "不完整",
    "UNACCEPTABLE": "不可接受",
    "PENDING": "待判断",
    "HIGH": "高",
    "MODERATE": "中",
    "LOW": "低",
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
    "bank_account": "银行账户",
    "listed_securities": "上市证券",
    "perishable_goods": "易腐货物",
    "bulk_commodity": "大宗商品",
    "ship": "船舶",
    "intangible_asset": "无形资产",
    "export_custom_goods": "出口定制货物",
    "co_owned": "共有",
    "third_party": "案外人所有",
    "uncertain": "权属不明",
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
            ("产品范围", "拟适用产品"),
            "公司内部拟适用条款及责任限额配置",
            "无法确认产品范围及责任限额",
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


def decline_reason_cn(reason: str) -> tuple[str, str]:
    """Return a concise decline title and its underwriting rule basis."""
    rules = [
        (
            ("产品范围不匹配",),
            "申请事项不在拟适用产品范围内",
            "承保事项超出内部拟适用产品或责任边界时不得承保。",
        ),
        (
            ("诉讼时效",),
            "基础债权时效风险已经实质化",
            "诉讼时效已明确届满且无中止、中断或重新确认依据，基础诉权存在确定性障碍。",
        ),
        (
            ("案外人",),
            "保全对象错误且拒绝纠正",
            "不得对与基础债务无关的案外人财产实施保全；已确认错误且未纠正的风险不可接受。",
        ),
        (
            ("依法不得保全", "专用账户", "全部账户"),
            "保全范围明显不当且拒绝纠正",
            "对依法不得保全财产、专用账户或全部账户实施未限定保全，且拒绝纠正，属于不可接受的错误保全风险。",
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
            "真实性或诚信风险不可接受",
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
    ]
    for keywords, title, basis in rules:
        if any(keyword in reason for keyword in keywords):
            return title, basis
    return "存在不可接受的承保风险", "该事实命中核保规则的一票否决事项。"


def build_chinese_report(
    result: str,
    cause_assessment: dict[str, Any],
    company_assessment: dict[str, Any],
    wrongful_assessment: dict[str, Any],
    requested_amount: float | None,
    claim_amount: float | None,
    hard_stops: list[str],
    referrals: list[str],
    conditions: list[str],
    data_gaps: list[str],
    warnings: list[str],
    decision_evidence: list[Any],
) -> dict[str, Any]:
    """Build the only object permitted to feed the human-readable report."""
    conclusion = REPORT_CONCLUSION_CN[result]
    if result == "DECLINE":
        conclusion_reason = f"已确认存在{len(hard_stops)}项拒保事项，不建议承保。"
        handling = "按拒保处理，并保留拒保事实和依据。"
    elif result == "PENDING_DOCUMENTS":
        conclusion_reason = f"仍缺少{len(data_gaps)}项关键材料或信息，暂不形成承保结论。"
        handling = "按补件清单逐项补齐并核验后重新审核。"
    elif result == "CONDITIONAL":
        conclusion_reason = f"需完成{len(conditions)}项承保前条件，全部核验通过后方可承保。"
        handling = "逐项落实承保条件，未完成前不得出单。"
    else:
        conclusion_reason = "现有材料未发现自动否决事项，建议承保。"
        handling = "按现有审核意见办理，并持续跟踪重要提示事项。"

    evidence = evidence_items_cn(decision_evidence)
    decline_reasons: list[dict[str, Any]] = []
    for index, reason in enumerate(hard_stops, start=1):
        title, rule_basis = decline_reason_cn(reason)
        decline_reasons.append(
            {
                "序号": index,
                "拒保理由": title,
                "事实依据": report_text_cn(reason),
                "规则依据": rule_basis,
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

    treaty_scope = REPORT_STATUS_CN.get(
        str(company_assessment.get("treaty_scope_status") or ""),
        "待核实",
    )
    capacity = REPORT_STATUS_CN.get(
        str(company_assessment.get("capacity_status") or ""),
        "待核实",
    )
    category_reasons = [
        report_text_cn(item)
        for item in company_assessment.get("classification_reasons", [])[:3]
    ]
    important_notes = [
        report_text_cn(item)
        for item in list(dict.fromkeys(referrals + warnings))[:5]
    ]
    condition_items = [
        {"序号": index, "承保条件": report_text_cn(item)}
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
            "疑似超额": excess_text,
            "我司业务分类": company_assessment.get("company_business_category") or "待核实",
            "分类理由": category_reasons,
            "合约情况": f"{treaty_scope}，{capacity}",
        },
        "补件清单": supplements if result == "PENDING_DOCUMENTS" else [],
        "拒保理由": decline_reasons if result == "DECLINE" else [],
        "承保条件": condition_items if result == "CONDITIONAL" else [],
        "重要提示": important_notes,
        "主要依据": evidence[:8],
        "报告限制": "正式报告只显示与本次结论直接相关的内容，不展示内部技术字段和英文状态码。",
    }


def assess_product_scope(
    case: dict[str, Any],
    hard_stops: list[str],
    data_gaps: list[str],
) -> dict[str, Any]:
    """Check internal proposed product fit without asking for an issued policy or guarantee."""
    scope = case.get("product_scope")
    if not isinstance(scope, dict) or scope.get("configured") is not True:
        add_unique(
            data_gaps,
            "缺少公司内部拟适用产品范围配置；该项不要求申请人提供已出具的保单或保函",
        )
        return {
            "status": "PENDING_CONFIGURATION",
            "decision_effect": "补充内部条款版本、承保阶段、地域及申请人适格范围后判断",
            "applicant_document_requirement": "不要求申请人提供已出具的保单或保函",
        }

    failures: list[str] = []
    if scope.get("preservation_type") not in {"property", "诉讼财产保全"}:
        failures.append("拟担保事项不是诉讼财产保全")
    for field, label in {
        "stage_eligible": "程序阶段不在拟适用产品范围内",
        "applicant_eligible": "申请人不在拟适用产品范围内",
        "territory_eligible": "地域不在拟适用产品范围内",
    }.items():
        if scope.get(field) is False:
            failures.append(label)
        elif scope.get(field) is None:
            add_unique(data_gaps, f"产品范围缺少{field}确认")
    if failures:
        for reason in failures:
            add_unique(hard_stops, f"拟适用产品范围不匹配：{reason}")
        status = "OUT_OF_SCOPE"
    elif any(scope.get(field) is None for field in (
        "stage_eligible",
        "applicant_eligible",
        "territory_eligible",
    )):
        status = "PENDING_INFORMATION"
    else:
        status = "IN_SCOPE"

    return {
        "status": status,
        "clause_name": scope.get("clause_name"),
        "clause_version": scope.get("clause_version"),
        "preservation_type": scope.get("preservation_type"),
        "stage_eligible": scope.get("stage_eligible"),
        "applicant_eligible": scope.get("applicant_eligible"),
        "territory_eligible": scope.get("territory_eligible"),
        "proposed_limit": get_number(scope.get("proposed_limit")),
        "decision_effect": "产品范围是内部拟适用条款检查，不是对已签发保单或保函的审核",
        "applicant_document_requirement": "不要求申请人提供已出具的保单或保函",
    }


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
    cautious_threshold = get_number(policy.get("cautious_amount_threshold"))
    restricted_threshold = get_number(policy.get("restricted_amount_threshold"))
    treaty_capacity = get_number(policy.get("treaty_capacity_per_risk"))
    construction_capacity = get_number(policy.get("construction_capacity"))
    outside_treaty_cap = get_number(policy.get("outside_treaty_business_cap"))
    retention_ratio = get_number(policy.get("retention_ratio"))
    cession_ratio = get_number(policy.get("cession_ratio"))
    cession_cap = get_number(policy.get("cession_cap"))
    parameter_issues = [
        name
        for name, value in {
            "cautious_amount_threshold": cautious_threshold,
            "restricted_amount_threshold": restricted_threshold,
            "treaty_capacity_per_risk": treaty_capacity,
            "construction_capacity": construction_capacity,
            "outside_treaty_business_cap": outside_treaty_cap,
            "retention_ratio": retention_ratio,
            "cession_ratio": cession_ratio,
            "cession_cap": cession_cap,
        }.items()
        if value is None
    ]

    product_scope = case.get("product_scope") or {}
    if not isinstance(product_scope, dict):
        product_scope = {}
    proposed_limit = get_number(product_scope.get("proposed_limit"))
    submitted_exposure = get_number(inputs.get("treaty_exposure_amount"))
    exposure_amount_conflict = (
        submitted_exposure is not None
        and proposed_limit is not None
        and submitted_exposure != proposed_limit
    )
    if submitted_exposure is not None:
        treaty_exposure_amount = submitted_exposure
        exposure_amount_basis = "company_classification_inputs.treaty_exposure_amount"
        exposure_amount_status = (
            "CONFLICT" if exposure_amount_conflict else "CONFIRMED_INPUT"
        )
    elif proposed_limit is not None:
        treaty_exposure_amount = proposed_limit
        exposure_amount_basis = "product_scope.proposed_limit"
        exposure_amount_status = "CONFIRMED_INPUT"
    else:
        treaty_exposure_amount = requested_amount
        exposure_amount_basis = "请求保全金额暂作最大保险责任金额的代理值；实际责任限额不同时须重新计算"
        exposure_amount_status = "PROVISIONAL_PROXY"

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

    simple_and_sufficient = inputs.get("case_simple_and_evidence_sufficient")
    encouraged_candidate = bool(
        cause_name
        and any(keyword in cause_name for keyword in ENCOURAGED_CAUSE_KEYWORDS)
    )
    if encouraged_candidate and simple_and_sufficient is True:
        matches["鼓励类"].append(
            f"案由“{cause_name}”列入原指引鼓励业务范围，且已确认案情简单、证据充分"
        )
    if "不当得利" in cause_name:
        if simple_and_sufficient is True:
            matches["鼓励类"].append("原指引鼓励业务表同时列有不当得利纠纷，且已满足鼓励类前提")
        conflicts.append("不当得利纠纷在原指引中同时列为鼓励类和谨慎类；满足鼓励类前提时仍按最严格分类优先取谨慎类")
    if cause_name and any(keyword in cause_name for keyword in CAUTIOUS_CAUSE_KEYWORDS):
        matches["谨慎类"].append(f"案由“{cause_name}”列入原指引谨慎业务范围")
    if dispute_type == "equity" or inputs.get("nonlisted_equity_dispute") is True:
        matches["谨慎类"].append("属于非上市公司股权纠纷")
    if (
        requested_amount is not None
        and cautious_threshold is not None
        and requested_amount >= cautious_threshold
    ):
        if restricted_threshold is not None and requested_amount < restricted_threshold:
            matches["谨慎类"].append("请求保全金额达到5000万元但未达到1亿元")
        elif restricted_threshold is not None:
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
    potential_excess = get_number(amount_scope.get("potential_excess_amount"))
    excess_review_note = None
    if potential_excess is not None and potential_excess > 0:
        excess_review_note = (
            f"识别到疑似超额{potential_excess:.2f}元，仅作事实提示；"
            "未将其自动映射为限制类或合约除外"
        )
    if (
        dispute_type in {"construction", "construction_contract"}
        and requested_amount is not None
        and construction_capacity is not None
        and requested_amount > construction_capacity
    ):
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
    if exposure_amount_status != "CONFIRMED_INPUT":
        missing_treaty_inputs.append("拟承保最大责任金额")
    if exposure_amount_conflict:
        missing_treaty_inputs.append("内部拟定责任限额与合约暴露金额不一致")
    if parameter_issues:
        missing_treaty_inputs.append("公司参数：" + "、".join(parameter_issues))

    treaty_exclusions: list[str] = []
    conduct = (case.get("wrongful_preservation_checks") or {}).get("conduct_and_disclosure") or {}
    if applicant.get("fraud_or_collusion_indicator") is True or conduct.get("collusion_indicator") is True:
        treaty_exclusions.append("被保险人与被告人存在恶意串通迹象")
    if inputs.get("defendant_intentional_or_gross_negligence_loss") is True:
        treaty_exclusions.append("损失由诉讼财产保全被告人的故意或重大过失造成")
    if inputs.get("unapproved_settlement_or_negotiation") is True:
        treaty_exclusions.append("未经分出人同意达成商谈、调解或和解结果")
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
    if (
        treaty_exposure_amount is not None
        and treaty_capacity is not None
        and treaty_exposure_amount > treaty_capacity
    ):
        outside_capacity = True
        capacity_reasons.append("最大保险责任金额超过单一危险单位8000万元合约容量")
    if (
        dispute_type in {"construction", "construction_contract"}
        and treaty_exposure_amount is not None
        and construction_capacity is not None
        and treaty_exposure_amount > construction_capacity
    ):
        outside_capacity = True
        capacity_reasons.append("建设工程施工合同纠纷最大保险责任金额超过3500万元合约容量")

    if treaty_exclusions:
        treaty_scope_status = "EXCLUDED"
        treaty_scope_reasons = treaty_exclusions
    elif missing_treaty_inputs:
        treaty_scope_status = "PENDING_INFORMATION"
        treaty_scope_reasons = [
            "缺少判断合约范围所需信息：" + "、".join(missing_treaty_inputs)
        ]
    else:
        treaty_scope_status = "APPLICABLE"
        treaty_scope_reasons = ["现有案由、程序及保全标的未命中指引摘要中的合约除外"]

    if parameter_issues or exposure_amount_status != "CONFIRMED_INPUT":
        capacity_status = "PENDING_INFORMATION"
        capacity_status_reasons = ["容量判断依赖经确认的最大责任金额及完整公司参数"]
    elif outside_capacity:
        capacity_status = "OUTSIDE_CAPACITY"
        capacity_status_reasons = capacity_reasons
    else:
        capacity_status = "WITHIN_CAPACITY"
        capacity_status_reasons = ["拟承保最大责任金额未超过适用容量"]

    if treaty_scope_status == "EXCLUDED":
        treaty_status = "EXCLUDED"
        treaty_reasons = treaty_scope_reasons
    elif capacity_status == "OUTSIDE_CAPACITY":
        treaty_status = "OUTSIDE_CAPACITY"
        treaty_reasons = capacity_status_reasons
    elif treaty_scope_status == "PENDING_INFORMATION" or capacity_status == "PENDING_INFORMATION":
        treaty_status = "PENDING_INFORMATION"
        treaty_reasons = list(dict.fromkeys(treaty_scope_reasons + capacity_status_reasons))
    else:
        treaty_status = "APPLICABLE"
        treaty_reasons = ["合约范围未见除外且拟承保最大责任金额处于现有容量内"]

    indicative_retention = (
        round(treaty_exposure_amount * retention_ratio, 2)
        if treaty_exposure_amount is not None and retention_ratio is not None
        else None
    )
    indicative_share = (
        round(treaty_exposure_amount * cession_ratio, 2)
        if treaty_exposure_amount is not None and cession_ratio is not None
        else None
    )
    indicative_cession = (
        min(indicative_share, cession_cap)
        if indicative_share is not None and cession_cap is not None
        else None
    )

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
        "classification_notes": [
            note
            for note in [
                (
                    "案由属于鼓励类候选，但尚未确认“案情简单、证据充分”，"
                    "因此不直接标为鼓励类"
                    if encouraged_candidate and simple_and_sufficient is not True
                    else None
                ),
                excess_review_note,
            ]
            if note
        ],
        "category_decision_effect": "业务分类须在报告标记并解释，但不得替代案件风险结论",
        "treaty_scope_status": treaty_scope_status,
        "treaty_scope_reasons": treaty_scope_reasons,
        "capacity_status": capacity_status,
        "capacity_status_reasons": capacity_status_reasons,
        "treaty_status": treaty_status,
        "treaty_reasons": treaty_reasons,
        "capacity_application": {
            "requested_amount": requested_amount,
            "treaty_exposure_amount": treaty_exposure_amount,
            "exposure_amount_basis": exposure_amount_basis,
            "exposure_amount_status": exposure_amount_status,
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
            "within_cap": (
                treaty_exposure_amount <= outside_treaty_cap
                if treaty_exposure_amount is not None
                and outside_treaty_cap is not None
                and treaty_status == "EXCLUDED"
                else None
            ),
            "decision_effect": "仅为合约外业务限额提示，不代表自动可承保",
        },
        "claims_conditions": [
            "损失须由最终且不可上诉的判决确认；调解或和解结果不当然满足合约条件",
            "未经分出人同意达成的商谈、调解或和解结果不属于当然适用范围",
        ],
        "parameter_version_status": (
            "VALID" if not parameter_issues else "INCOMPLETE"
        ),
        "parameter_issues": parameter_issues,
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
    amount_status = "NOT_ASSESSED"
    if requested_amount is not None and net_supportable is not None:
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
                "条件承保、拒保、业务分类变化或合约状态变化。",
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
            add_unique(referrals, "已识别无关案外人财产，须在承保前专项确认可纠正状态")
            add_unique(conditions, "承保前移除或更换无关案外人财产并留存可验证证据")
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
            "is_potential_excess": excess_amount > 0 if excess_amount is not None else None,
            "correction_status": correction_status or None,
            "decision_effect": (
                "仅提示是否疑似超额、超额金额及超额比例；"
                "是否构成核保指引意义上的超额保全须由人工结合案情判断"
            ),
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

    product_scope_assessment = assess_product_scope(case, hard_stops, data_gaps)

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
                add_unique(conditions, f"承保前移除或更换保全标的{index}并留存纠正证据")
                if not correction_status:
                    add_unique(data_gaps, f"保全标的{index}缺少correction_status")
        elif ownership in {"uncertain", "co_owned"}:
            add_unique(referrals, f"保全标的{index}权属为{ownership}，需专项核查")
        if obj.get("statutory_prohibited") is True:
            if correction_status in {"refused", "implemented_uncorrected"}:
                add_unique(hard_stops, f"保全标的{index}属于依法不得保全财产且未纠正")
            elif correction_status == "removed_or_replaced":
                add_unique(warnings, f"保全标的{index}曾命中依法不得保全范围，现已移除或更换")
            else:
                add_unique(referrals, f"保全标的{index}疑似依法不得保全，须专项核验")
                add_unique(conditions, f"承保前排除或更换保全标的{index}")
            if not obj.get("prohibited_reason"):
                add_unique(data_gaps, f"保全标的{index}缺少依法不得保全的具体依据")
        if obj_type in HIGH_SEVERITY_ASSETS:
            add_unique(referrals, f"高严重度保全标的：{obj_type}")
        if obj_type == "bank_account":
            if obj.get("special_account") is True:
                if correction_status in {"refused", "implemented_uncorrected"}:
                    add_unique(hard_stops, "拟冻结工资、税款、监管或其他专用账户且拒绝纠正")
                else:
                    add_unique(referrals, "拟冻结工资、税款、监管或其他专用账户，须排除或更换")
                    add_unique(conditions, "承保前排除或更换专用账户并留存纠正证据")
            if obj.get("basic_operating_account") is True:
                add_unique(referrals, "拟冻结基本经营账户，存在经营中断和融资利差风险")
                add_unique(conditions, "优先改为限额冻结一般账户或其他低损害财产")
            if obj.get("all_accounts_requested") is True:
                if correction_status in {"refused", "implemented_uncorrected"}:
                    add_unique(hard_stops, "拟无差别冻结被申请人全部账户且拒绝纠正")
                else:
                    add_unique(referrals, "拟无差别冻结全部账户，须改为明确账户及限额冻结")
                    add_unique(conditions, "承保前限定冻结账户及金额并留存纠正证据")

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
    if hard_stops and not decision_evidence:
        add_unique(
            data_gaps,
            "存在否决事项但缺少decision_evidence证据锚点，须补充来源文件、页码或段落",
        )

    if hard_stops:
        result = "DECLINE"
    elif data_gaps:
        result = "PENDING_DOCUMENTS"
    elif conditions:
        result = "CONDITIONAL"
    else:
        result = "NO_AUTOMATIC_OBJECTION"
    review_route = (
        "SPECIALIST_REVIEW_REQUIRED" if referrals else "STANDARD_REVIEW"
    )
    evidence_status = "INCOMPLETE" if data_gaps else "COMPLETE"
    if hard_stops:
        legal_risk_level = "UNACCEPTABLE"
    elif data_gaps:
        legal_risk_level = "PENDING"
    elif referrals:
        legal_risk_level = "HIGH"
    elif conditions:
        legal_risk_level = "MODERATE"
    else:
        legal_risk_level = "LOW"
    final_recommendation_ready = (
        not data_gaps
        and not referrals
        and product_scope_assessment.get("status") == "IN_SCOPE"
    )

    merits_assessment = {
        "dispute_type": base.get("type"),
        "claim_amount": claim_amount,
        "evidence_strength": base.get("evidence_strength"),
        "standing": base.get("standing"),
        "jurisdiction": base.get("jurisdiction"),
        "limitation": base.get("limitation"),
        "adverse_facts_disclosed": base.get("adverse_facts_disclosed"),
    }
    preservation_assessment = {
        "requested_amount": requested_amount,
        "necessity_evidence": preservation.get("necessity_evidence"),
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
        company_business_and_treaty_assessment,
        wrongful_preservation_assessment,
        requested_amount,
        claim_amount,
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
            "final_recommendation_ready": final_recommendation_ready,
        },
        "document_ingestion_assessment": document_ingestion_assessment,
        "cause_of_action_assessment": cause_assessment,
        "product_scope_assessment": product_scope_assessment,
        "company_business_and_treaty_assessment": company_business_and_treaty_assessment,
        "wrongful_preservation_risk_assessment": wrongful_preservation_assessment,
        "merits_assessment": merits_assessment,
        "preservation_assessment": preservation_assessment,
        "applicant_assessment": applicant_assessment,
        "defence_and_indemnity_path": {
            "defence_trigger_status": liability_path.get(
                "defence_trigger_status", "NOT_ASSESSED"
            ),
            "fault_status": liability_path.get("fault_status", "NOT_ASSESSED"),
            "loss_status": liability_path.get("loss_status", "NOT_ASSESSED"),
            "causation_status": liability_path.get(
                "causation_status", "NOT_ASSESSED"
            ),
            "coverage_scope_status": liability_path.get(
                "coverage_scope_status", "NOT_ASSESSED"
            ),
            "decision_effect": (
                "仅记录抗辩费用触发与赔偿责任成立路径，不预测律师服务费、"
                "赔款或期望理赔成本"
            ),
        },
        "evidence_traceability": {
            "status": evidence_status,
            "entries": decision_evidence,
            "entry_count": len(decision_evidence),
            "required_fields": ["finding_id", "source_file", "page_or_paragraph"],
        },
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
            "结构化筛查不替代核保人法律判断；专项复核路径与主筛查结论分开，"
            "未发现自动否决事项也不等于已经完成最终承保审批。"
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
