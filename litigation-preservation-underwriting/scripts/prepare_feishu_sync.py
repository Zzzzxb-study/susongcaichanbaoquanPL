#!/usr/bin/env python3
"""Build a deterministic, secret-free Feishu Base sync manifest for one case."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCREENING_CONCLUSIONS = {
    "PENDING_DOCUMENTS": "补件后审",
    "DECLINE": "拒保",
    "CONDITIONAL": "条件承保",
    "NO_AUTOMATIC_OBJECTION": "未见自动否决",
    # 兼容旧版结构化结果
    "CONDITIONAL_ACCEPT": "条件承保",
    "ACCEPT": "承保",
}
TREATY_STATUSES = {
    "APPLICABLE": "适用",
    "EXCLUDED": "合约除外",
    "OUTSIDE_CAPACITY": "超过合约容量",
    # 兼容旧版结构化结果
    "CAPACITY_EXCEEDED": "超过合约容量",
    "PENDING_INFORMATION": "待核实",
}
FINAL_STATUSES = {"已承保", "已拒保", "已归档"}
SENSITIVE_LONG_NUMBER = re.compile(r"(?<!\d)\d{12,19}(?!\d)")
ID_CARD = re.compile(r"(?<!\d)\d{17}[\dXx](?!\w)")
SUPPLEMENT_LINE = re.compile(r"^\s*(\d+)[\.、]\s*(.+?)\s*[；。]?\s*$")


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON顶层必须为对象：{path}")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_text(value: Any, limit: int = 1200) -> str:
    text = str(value or "").strip()
    text = ID_CARD.sub("[已脱敏证件号]", text)
    text = SENSITIVE_LONG_NUMBER.sub("[已脱敏长号码]", text)
    return text[:limit]


def compact_fields(fields: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in fields.items() if value not in (None, "", [], {})}


def approval_is_valid(path: Path, case_id: str, final_status: str) -> bool:
    if not path.is_file():
        return False
    try:
        approval = load_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return False
    return bool(
        approval.get("approved") is True
        and str(approval.get("case_id") or "") == case_id
        and str(approval.get("approved_status") or "") == final_status
        and str(approval.get("approved_by") or "").strip()
        and str(approval.get("approved_at") or "").strip()
    )


def to_datetime(value: str | None) -> str | None:
    if not value:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return f"{value} 00:00:00"
    return value


def latest_review_file(project_dir: Path, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"审核结果不存在：{path}")
        return path
    candidates = sorted((project_dir / "04-审核报告").glob("review-result-v*.json"))
    if not candidates:
        raise FileNotFoundError("04-审核报告中没有review-result-v*.json")
    return candidates[-1]


def version_from(metadata: dict[str, Any], review_path: Path) -> str:
    version = str(metadata.get("latest_review_version") or "")
    if re.fullmatch(r"v\d{3}", version):
        return version
    match = re.search(r"(v\d{3})", review_path.name)
    return match.group(1) if match else "v001"


def parse_supplement_tasks(project_dir: Path, case_id: str, version: str, review: dict[str, Any], review_date: str) -> list[dict[str, Any]]:
    preferred = project_dir / "05-补件与复审" / f"补件清单-{version}.md"
    candidates = [preferred] if preferred.is_file() else sorted((project_dir / "05-补件与复审").glob("补件清单-*.md"))
    items: list[str] = []
    if candidates:
        for line in candidates[-1].read_text(encoding="utf-8").splitlines():
            match = SUPPLEMENT_LINE.match(line)
            if match:
                items.append(clean_text(match.group(2), 500))
    if not items:
        items.extend(clean_text(item, 500) for item in review.get("data_gaps", []) if item)
    return [
        {
            "entity": "supplement",
            "table_alias": "补件任务",
            "key_field": "补件任务ID",
            "key_value": f"SUP-{case_id}-{index:03d}",
            "mode": "create_or_update",
            "fields": compact_fields(
                {
                    "补件任务ID": f"SUP-{case_id}-{index:03d}",
                    "补件类别": "审核补件",
                    "补件事项": item,
                    "提出人": "审核人",
                    "提出日期": to_datetime(review_date),
                    "任务状态": "待提交",
                    "原件核验状态": "未核验",
                    "对结论影响": "影响案件风险判断或承保条件，详见审核报告",
                    "催办次数": 0,
                }
            ),
            "relations": [{"field": "案件ID", "target_entity": "case", "target_key": case_id}],
        }
        for index, item in enumerate(items, start=1)
    ]


def build_manifest(project_dir: Path, review_path: Path) -> dict[str, Any]:
    metadata_path = project_dir / "case-meta.json"
    tracking_path = project_dir / "tracking-record.json"
    metadata = load_json(metadata_path)
    tracking = load_json(tracking_path) if tracking_path.is_file() else {}
    review = load_json(review_path)
    case_id = str(metadata.get("case_id") or "")
    if not re.fullmatch(r"SZX-\d{8}-\d{5}", case_id):
        raise ValueError("case-meta.json缺少有效case_id")
    version = version_from(metadata, review_path)
    assessment = review.get("company_business_and_treaty_assessment") or {}
    cause = review.get("cause_of_action_assessment") or {}
    ingestion = review.get("document_ingestion_assessment") or {}
    amount_scope = (review.get("wrongful_preservation_risk_assessment") or {}).get("amount_scope") or {}
    dimensions = review.get("decision_dimensions") or {}
    product_scope = review.get("product_scope_assessment") or {}
    screening = str(review.get("screening_result") or "")
    conclusion = str(metadata.get("current_underwriting_conclusion") or SCREENING_CONCLUSIONS.get(screening, ""))
    category = str(metadata.get("company_business_category") or assessment.get("company_business_category") or "")
    raw_treaty = str(metadata.get("treaty_status") or assessment.get("treaty_status") or "")
    treaty_status = TREATY_STATUSES.get(raw_treaty, raw_treaty)
    review_date = str(metadata.get("latest_review_date") or review.get("review_date") or "")
    requested_amount = metadata.get("current_preservation_amount")
    if requested_amount is None:
        requested_amount = (review.get("amounts") or {}).get("requested_amount")
    report_url = str(tracking.get("latest_report_url") or "")
    risks = [*review.get("hard_stops", []), *review.get("data_gaps", []), *review.get("conditions", [])]
    risk_summary = clean_text("；".join(str(item) for item in risks[:6]), 1000)

    case_fields = compact_fields(
        {
            "案件ID": case_id,
            "项目名称": metadata.get("project_name"),
            "首次收件日期": to_datetime(str(metadata.get("first_received_date") or "")),
            "申请人简称": clean_text(metadata.get("applicant_short_name"), 100),
            "被申请人简称": clean_text(metadata.get("defendant_short_name"), 100),
            "标准案由": cause.get("standard_name") or metadata.get("standard_cause_of_action"),
            "请求保全金额": requested_amount,
            "审慎可支持债权净额": amount_scope.get("net_supportable_amount"),
            "当前状态": metadata.get("current_status"),
            "案件风险结论": conclusion,
            "我司业务分类": category,
            "合约适用状态": treaty_status,
            "OCR质量": ingestion.get("status"),
            "最近审核日期": to_datetime(review_date),
            "核心风险摘要": risk_summary,
            "最新报告链接": report_url,
            "备注": f"本地审核版本{version}；飞书仅作跟踪摘要",
        }
    )
    review_id = f"REV-{case_id}-{version}"
    potential_excess = amount_scope.get("potential_excess_amount")
    review_fields = compact_fields(
        {
            "审核记录ID": review_id,
            "审核版本": version,
            "审核日期": to_datetime(review_date),
            "审核人": "待人工签署",
            "审核阶段": "初审" if version == "v001" else "复审",
            "案件风险结论": conclusion,
            "我司业务分类": category,
            "合约适用状态": treaty_status,
            "请求保全金额": requested_amount,
            "审慎可支持债权净额": amount_scope.get("net_supportable_amount"),
            "疑似超额金额": potential_excess,
            "超额比例": amount_scope.get("excess_ratio_of_requested_amount"),
            "是否疑似超额": "是" if amount_scope.get("is_potential_excess") is True else ("否" if amount_scope.get("is_potential_excess") is False else "未核定"),
            "专项复核路径": dimensions.get("review_route"),
            "证据状态": dimensions.get("evidence_status"),
            "法律风险等级": dimensions.get("legal_risk_level"),
            "最终建议就绪": dimensions.get("final_recommendation_ready"),
            "内部产品范围": product_scope.get("status"),
            "合约范围状态": assessment.get("treaty_scope_status"),
            "容量状态": assessment.get("capacity_status"),
            "一票否决数": len(review.get("hard_stops", [])),
            "资料缺口数": len(review.get("data_gaps", [])),
            "承保条件数": len(review.get("conditions", [])),
            "与上版变化": "首版" if version == "v001" else "详见复审报告",
            "报告链接": report_url,
            "下一动作": clean_text("；".join(str(item) for item in review.get("conditions", [])[:3]), 500),
            "签署状态": "待签署",
            "备注": clean_text(review.get("disclaimer"), 500),
        }
    )
    operations: list[dict[str, Any]] = [
        {
            "entity": "case",
            "table_alias": "案件台账",
            "key_field": "案件ID",
            "key_value": case_id,
            "mode": "create_or_update",
            "fields": case_fields,
            "relations": [],
        },
        {
            "entity": "review",
            "table_alias": "审核记录",
            "key_field": "审核记录ID",
            "key_value": review_id,
            "mode": "create_or_update",
            "fields": review_fields,
            "relations": [{"field": "案件ID", "target_entity": "case", "target_key": case_id}],
        },
    ]
    operations.extend(parse_supplement_tasks(project_dir, case_id, version, review, review_date))

    table_config = tracking.get("feishu_tables") if isinstance(tracking.get("feishu_tables"), dict) else {}
    tables = {
        "案件台账": str((table_config.get("案件台账") or {}).get("table_id") or "案件台账"),
        "审核记录": str((table_config.get("审核记录") or {}).get("table_id") or "审核记录"),
        "补件任务": str((table_config.get("补件任务") or {}).get("table_id") or "补件任务"),
    }
    base_token = str(tracking.get("feishu_base_token") or tracking.get("feishu_app_token") or "")
    base_url = str(tracking.get("feishu_base_url") or "")
    blockers: list[str] = []
    if not base_token and not base_url:
        blockers.append("tracking-record.json未配置feishu_base_token或feishu_base_url")
    approval_path = project_dir / "06-审批与归档" / "approval-confirmation.json"
    current_status = str(metadata.get("current_status") or "")
    if current_status in FINAL_STATUSES and not approval_is_valid(approval_path, case_id, current_status):
        blockers.append("最终状态写入前缺少有效approval-confirmation.json：须包含approved=true、匹配的case_id/approved_status、approved_by和approved_at")

    manifest = {
        "schema_version": "1.0",
        "kind": "litigation_preservation_feishu_sync",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "case_id": case_id,
        "review_version": version,
        "target": {
            "provider": "feishu_base",
            "base_url": base_url,
            "base_token": base_token,
            "tables": tables,
        },
        "source_hashes": {
            "case_meta_sha256": sha256_file(metadata_path),
            "review_result_sha256": sha256_file(review_path),
        },
        "operations": operations,
        "write_policy": {
            "read_fields_before_write": True,
            "lookup_by_business_key_before_create": True,
            "require_exactly_zero_or_one_match": True,
            "update_requires_record_id": True,
            "write_relations_after_parent_record_id_resolved": True,
            "serial_writes_only": True,
            "read_back_and_compare": True,
            "deletion_allowed": False,
            "secrets_allowed_in_payload": False,
            "final_status_requires_approval_confirmation": True,
        },
        "execution": {
            "ready": not blockers,
            "blockers": blockers,
            "preferred_adapters": ["openclaw_feishu_base_tools", "lark-cli", "feishu_openapi_mcp"],
        },
    }
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="生成诉责险案件飞书多维表格同步载荷")
    parser.add_argument("project_dir")
    parser.add_argument("--review-result")
    parser.add_argument("--output")
    parser.add_argument("--no-update-tracking", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        project_dir = Path(args.project_dir).resolve()
        if not project_dir.is_dir():
            raise FileNotFoundError(f"案件项目不存在：{project_dir}")
        review_path = latest_review_file(project_dir, args.review_result)
        manifest = build_manifest(project_dir, review_path)
        version = manifest["review_version"]
        output_path = Path(args.output).resolve() if args.output else project_dir / "06-审批与归档" / f"feishu-sync-payload-{version}.json"
        write_json(output_path, manifest)
        payload_hash = sha256_file(output_path)
        if not args.no_update_tracking:
            tracking_path = project_dir / "tracking-record.json"
            tracking = load_json(tracking_path) if tracking_path.is_file() else {}
            tracking.update(
                {
                    "case_id": manifest["case_id"],
                    "project_name": project_dir.name,
                    "sync_status": "待同步" if manifest["execution"]["ready"] else "待配置",
                    "last_payload_path": str(output_path.relative_to(project_dir)),
                    "last_payload_sha256": payload_hash,
                }
            )
            write_json(tracking_path, tracking)
        print(json.dumps({"status": "PASS", "output": str(output_path), "sha256": payload_hash, "ready": manifest["execution"]["ready"], "blockers": manifest["execution"]["blockers"], "operation_count": len(manifest["operations"])}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
