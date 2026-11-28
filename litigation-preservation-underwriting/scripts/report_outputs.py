#!/usr/bin/env python3
"""Registered filenames and metadata updates for formal underwriting reports."""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Mapping


VERSION_PATTERN = re.compile(r"^v\d{3}$")
VERSION_IN_HTML_PATTERN = re.compile(r"(v\d{3})(?=\.html$)", re.IGNORECASE)
WINDOWS_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
FORMAL_EXTENSIONS = {".md", ".html", ".pdf"}
OUTPUT_FIELDS = {
    "markdown": (".md", "latest_report_markdown"),
    "html": (".html", "latest_report_html"),
    "pdf": (".pdf", "latest_report_pdf"),
}


def validate_version(version: str) -> str:
    """Return a valid three-digit review version or raise."""
    normalized = str(version or "").strip()
    if not VERSION_PATTERN.fullmatch(normalized):
        raise ValueError("审核版本必须符合vNNN，例如v001")
    return normalized


def load_case_meta(meta_path: Path) -> dict[str, Any]:
    """Load case metadata and require a safe registered project name."""
    path = Path(meta_path).resolve()
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("case-meta.json顶层必须为对象")
    project_name = str(value.get("project_name") or "").strip()
    if not project_name:
        raise ValueError("case-meta.json缺少project_name")
    if WINDOWS_INVALID.search(project_name) or Path(project_name).name != project_name:
        raise ValueError("project_name不得包含路径分隔符或Windows禁用字符")
    value["project_name"] = project_name
    return value


def formal_report_name(metadata: Mapping[str, Any], version: str, extension: str) -> str:
    """Build one formal filename from registered metadata and review version."""
    normalized_version = validate_version(version)
    suffix = str(extension or "").lower()
    if suffix and not suffix.startswith("."):
        suffix = f".{suffix}"
    if suffix not in FORMAL_EXTENSIONS:
        raise ValueError("正式报告扩展名只允许.md、.html或.pdf")
    project_name = str(metadata.get("project_name") or "").strip()
    if not project_name:
        raise ValueError("登记信息缺少project_name")
    if WINDOWS_INVALID.search(project_name) or Path(project_name).name != project_name:
        raise ValueError("project_name不得包含路径分隔符或Windows禁用字符")
    return f"{project_name}-诉责险审核报告-{normalized_version}{suffix}"


def find_case_meta(start: Path) -> Path:
    """Find the nearest case-meta.json at or above a report path."""
    resolved = Path(start).resolve()
    current = resolved.parent if resolved.is_file() else resolved
    for folder in (current, *current.parents):
        candidate = folder / "case-meta.json"
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError("未找到case-meta.json，请通过--case-meta指定案件登记文件")


def version_from_html_name(html_path: Path, metadata: Mapping[str, Any]) -> str:
    """Validate a formal HTML filename and return its review version."""
    path = Path(html_path)
    match = VERSION_IN_HTML_PATTERN.search(path.name)
    if not match:
        raise ValueError("HTML文件名缺少vNNN审核版本，期望使用登记项目名称-诉责险审核报告-vNNN.html")
    version = validate_version(match.group(1).lower())
    expected = formal_report_name(metadata, version, ".html")
    if path.name != expected:
        raise ValueError(f"HTML文件名与登记信息不一致，期望：{expected}")
    return version


def _relative_project_path(project_dir: Path, output_path: Path) -> str:
    try:
        relative = output_path.resolve().relative_to(project_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"正式报告必须位于案件项目目录内：{output_path}") from exc
    return relative.as_posix()


def _save_case_meta(path: Path, metadata: dict[str, Any]) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(metadata, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def register_review_result(
    meta_path: Path, version: str, result_path: Path, conclusion: str
) -> None:
    """Record the latest review within its own case project."""
    metadata = load_case_meta(meta_path)
    version = validate_version(version)
    previous = str(metadata.get("latest_review_version") or "").strip()
    if previous and previous > version:
        return
    if previous != version:
        for _, field in OUTPUT_FIELDS.values():
            metadata.pop(field, None)
    metadata["latest_review_version"] = version
    metadata["latest_review_result"] = _relative_project_path(meta_path.parent, result_path)
    metadata["current_risk_conclusion"] = conclusion
    _save_case_meta(meta_path, metadata)


def register_latest_outputs(
    meta_path: Path,
    version: str,
    outputs: Mapping[str, Path],
) -> bool:
    """Atomically register existing formal outputs when version is current."""
    path = Path(meta_path).resolve()
    metadata = load_case_meta(path)
    normalized_version = validate_version(version)
    project_dir = path.parent
    updates: dict[str, str] = {}

    for kind, output in outputs.items():
        if kind not in OUTPUT_FIELDS:
            raise ValueError(f"未知正式报告类型：{kind}")
        suffix, field = OUTPUT_FIELDS[kind]
        output_path = Path(output).resolve()
        if not output_path.is_file():
            raise FileNotFoundError(f"正式报告不存在：{output_path}")
        expected_name = formal_report_name(metadata, normalized_version, suffix)
        if output_path.name != expected_name:
            raise ValueError(f"{kind}文件名与登记信息不一致，期望：{expected_name}")
        updates[field] = _relative_project_path(project_dir, output_path)

    latest_version = str(metadata.get("latest_review_version") or "").strip()
    if latest_version and latest_version != normalized_version:
        return False
    if not latest_version:
        metadata["latest_review_version"] = normalized_version
    metadata.update(updates)

    _save_case_meta(path, metadata)
    return True
