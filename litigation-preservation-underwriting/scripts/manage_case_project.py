#!/usr/bin/env python3
"""Create and validate independent litigation-preservation case projects."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


CASE_ID_PATTERN = re.compile(r"^SZX-(\d{8})-(\d{5})$")
PROJECT_PATTERN = re.compile(r"^(\d{8})-(\d{5})-(.+)-(.+)$")
REQUIRED_DIRS = [
    "01-原始材料",
    "02-OCR解析",
    "03-结构化输入",
    "04-审核报告",
    "05-补件与复审",
    "06-审批与归档",
]
WINDOWS_INVALID = re.compile(r'[<>:"/\\|?*：／＼｜？＊＜＞＂\x00-\x1f]')


def normalize_date(value: str) -> str:
    compact = value.replace("-", "")
    if not re.fullmatch(r"\d{8}", compact):
        raise ValueError("首次收件日期必须为YYYY-MM-DD或YYYYMMDD")
    parsed = datetime.strptime(compact, "%Y%m%d").date()
    if parsed > date.today():
        raise ValueError("首次收件日期不能晚于当前日期")
    return compact


def sanitize_name(value: str, max_length: int = 24) -> str:
    cleaned = WINDOWS_INVALID.sub("-", value.strip())
    cleaned = re.sub(r"\s+", "", cleaned)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-. ")
    if not cleaned:
        raise ValueError("申请人简称清理后为空")
    return cleaned[:max_length]


def parse_amount(value: str) -> Decimal:
    try:
        amount = Decimal(value.replace(",", "").strip())
    except InvalidOperation as exc:
        raise ValueError("保全金额必须为人民币元数值") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValueError("保全金额必须大于0")
    return amount.quantize(Decimal("0.01"))


def format_amount_label(amount: Decimal) -> str:
    if amount < Decimal("10000") and amount == amount.to_integral():
        return f"{int(amount)}元"
    wan = amount / Decimal("10000")
    # Decimal.normalize() already removes insignificant decimal places.  Do
    # not strip zeroes from the fixed-point string because an integer such as
    # 8000 would otherwise be shortened to 8.
    text = format(wan.normalize(), "f")
    return f"{text}万元"


def next_sequence(project_root: Path) -> int:
    maximum = 0
    if project_root.exists():
        for item in project_root.iterdir():
            if not item.is_dir():
                continue
            match = PROJECT_PATTERN.match(item.name)
            if match:
                maximum = max(maximum, int(match.group(2)))
    return maximum + 1


def resolve_case_id(received_date: str, project_root: Path, case_id: str | None) -> tuple[str, int]:
    if case_id:
        match = CASE_ID_PATTERN.fullmatch(case_id)
        if not match:
            raise ValueError("案件ID必须符合SZX-YYYYMMDD-NNNNN")
        if match.group(1) != received_date:
            raise ValueError("案件ID日期必须与首次收件日期一致")
        return case_id, int(match.group(2))
    sequence = next_sequence(project_root)
    if sequence > 99999:
        raise ValueError("本地案件流水号已超过五位上限")
    return f"SZX-{received_date}-{sequence:05d}", sequence


def copy_sources(sources: list[Path], target: Path) -> list[str]:
    copied: list[str] = []
    for source in sources:
        if not source.exists():
            raise FileNotFoundError(f"原始材料不存在：{source}")
        if source.is_dir():
            candidates = [item for item in source.iterdir() if item.is_file()]
        else:
            candidates = [source]
        for item in candidates:
            destination = target / item.name
            if destination.exists():
                raise FileExistsError(f"拒绝覆盖项目内同名材料：{destination.name}")
            shutil.copy2(item, destination)
            copied.append(destination.name)
    return copied


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def create_project(args: argparse.Namespace) -> dict[str, Any]:
    project_root = Path(args.project_root).resolve()
    received_date = normalize_date(args.received_date)
    applicant = sanitize_name(args.applicant)
    amount = parse_amount(args.preservation_amount)
    case_id, sequence = resolve_case_id(received_date, project_root, args.case_id)
    amount_label = format_amount_label(amount)
    project_name = f"{received_date}-{sequence:05d}-{applicant}-{amount_label}"
    project_dir = project_root / project_name

    if project_dir.exists():
        raise FileExistsError(f"案件项目已存在：{project_dir}")
    if args.dry_run:
        return {"case_id": case_id, "project_name": project_name, "project_dir": str(project_dir), "dry_run": True}

    project_dir.mkdir(parents=True)
    for name in REQUIRED_DIRS:
        (project_dir / name).mkdir()

    copied = copy_sources([Path(item).resolve() for item in args.source], project_dir / "01-原始材料")
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    metadata = {
        "schema_version": "1.0",
        "case_id": case_id,
        "project_name": project_name,
        "project_dir": str(project_dir),
        "first_received_date": datetime.strptime(received_date, "%Y%m%d").date().isoformat(),
        "applicant_short_name": applicant,
        "defendant_short_name": args.defendant or "",
        "standard_cause_of_action": args.cause or "",
        "initial_preservation_amount": float(amount),
        "current_preservation_amount": float(amount),
        "amount_currency": "CNY",
        "current_status": "新收件",
        "current_underwriting_conclusion": "",
        "company_business_category": "",
        "treaty_status": "",
        "created_at_utc": created_at,
        "source_files": copied,
        "naming_note": "目录名称保存首次收件口径；金额或名称变化时更新元数据，不自动重命名目录。",
    }
    write_json(project_dir / "case-meta.json", metadata)

    tracking = {
        "case_id": case_id,
        "project_name": project_name,
        "local_tracker_workbook": "../诉责险案件审核跟踪表.xlsx",
        "local_tracker_sheet": "案件台账",
        "sync_status": "未接入飞书",
        "feishu_base_url": "",
        "feishu_base_token": "",
        "feishu_tables": {
            "案件台账": {"table_id": "案件台账"},
            "审核记录": {"table_id": "审核记录"},
            "补件任务": {"table_id": "补件任务"},
        },
        "feishu_records": {"case": "", "reviews": {}, "supplements": {}},
        "last_payload_path": "",
        "last_payload_sha256": "",
        "last_synced_at": "",
        "last_sync_result": "",
    }
    write_json(project_dir / "tracking-record.json", tracking)

    index_text = f"""# 诉责险案件项目卡

- 案件ID：`{case_id}`
- 项目名称：`{project_name}`
- 首次收件日期：{metadata['first_received_date']}
- 申请人简称：{applicant}
- 被申请人简称：{args.defendant or '待填写'}
- 标准案由：{args.cause or '待判断'}
- 首次请求保全金额：{amount}元
- 当前状态：新收件

## 目录用途

- `01-原始材料`：原文件，只追加，不覆盖；
- `02-OCR解析`：MinerU解析、质量报告和页码证据；
- `03-结构化输入`：案件JSON，使用v001、v002版本；
- `04-审核报告`：结构化结果、MD、HTML和正式报告；
- `05-补件与复审`：逐项补件、复审报告及版本差异；
- `06-审批与归档`：最终签署、业务决定和归档清单。

目录名记录首次收件口径。申请人名称、保全金额或结论变化时更新 `case-meta.json` 和案件台账，不覆盖历史文件。
"""
    (project_dir / "project-index.md").write_text(index_text, encoding="utf-8")
    return {"case_id": case_id, "project_name": project_name, "project_dir": str(project_dir), "copied_sources": copied}


def validate_project(args: argparse.Namespace) -> dict[str, Any]:
    project_dir = Path(args.project_dir).resolve()
    errors: list[str] = []
    if not project_dir.is_dir():
        errors.append("项目目录不存在")
    for name in ["case-meta.json", "project-index.md", "tracking-record.json", *REQUIRED_DIRS]:
        if not (project_dir / name).exists():
            errors.append(f"缺少：{name}")
    metadata: dict[str, Any] = {}
    if (project_dir / "case-meta.json").exists():
        try:
            metadata = json.loads((project_dir / "case-meta.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"case-meta.json无效：{exc}")
    case_id = str(metadata.get("case_id") or "")
    if case_id and not CASE_ID_PATTERN.fullmatch(case_id):
        errors.append("case_id格式无效")
    return {"status": "PASS" if not errors else "FAIL", "project_dir": str(project_dir), "case_id": case_id, "errors": errors}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="诉责险独立案件项目管理")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create", help="创建标准案件项目")
    create.add_argument("--received-date", required=True)
    create.add_argument("--applicant", required=True)
    create.add_argument("--preservation-amount", required=True, help="人民币元")
    create.add_argument("--case-id")
    create.add_argument("--defendant")
    create.add_argument("--cause")
    create.add_argument("--source", action="append", default=[])
    create.add_argument("--project-root", default="案件项目")
    create.add_argument("--dry-run", action="store_true")
    validate = subparsers.add_parser("validate", help="校验案件项目目录")
    validate.add_argument("project_dir")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        result = create_project(args) if args.command == "create" else validate_project(args)
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
