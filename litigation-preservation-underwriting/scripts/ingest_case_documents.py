#!/usr/bin/env python3
"""Secure MinerU Precision API intake for litigation-preservation underwriting.

The script deliberately keeps OCR separate from underwriting. It never prints
tokens or signed URLs and it emits page-addressable evidence plus a QA gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit, urlunsplit


DEFAULT_CONFIG = {
    "api_base_url": "https://mineru.net/api/v4",
    "model_version": "pipeline",
    "language": "ch",
    "enable_table": True,
    "enable_formula": False,
    "batch_size": 50,
    "parallel_upload_workers": 4,
    "max_file_bytes": 200 * 1024 * 1024,
    "max_extracted_bytes": 1024 * 1024 * 1024,
    "request_timeout_seconds": 60,
    "upload_timeout_seconds": 300,
    "poll_interval_seconds": 5,
    "poll_timeout_seconds": 1800,
    "allowed_extensions": [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx", ".ppt", ".pptx"],
    "allowed_url_host_suffixes": ["mineru.net", "aliyuncs.com", "openxlab.org.cn"],
    "pdf_text_sample_pages": 5,
    "pdf_text_chars_per_page_threshold": 80,
    "minimum_page_text_chars": 20,
    "maximum_empty_page_ratio": 0.2,
}


class IntakeError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_config(path: Path | None) -> dict[str, Any]:
    config = dict(DEFAULT_CONFIG)
    if path:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise IntakeError("参数文件必须是 JSON 对象")
        config.update(loaded)
    config["batch_size"] = min(50, max(1, int(config["batch_size"])))
    config["parallel_upload_workers"] = min(
        8,
        max(1, int(config["parallel_upload_workers"])),
    )
    return config


def get_token() -> tuple[str | None, str | None]:
    for name in ("MINERU_API_TOKEN", "MINERU_TOKEN"):
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip(), name
    return None, None


def sanitize_url(value: str) -> str:
    try:
        parts = urlsplit(value)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    except Exception:
        return "<redacted-url>"


def sanitize_error(value: Any) -> str:
    text = str(value)
    return re.sub(r"https://[^\s\"']+", lambda match: sanitize_url(match.group(0)), text)[:500]


def validate_remote_url(value: str, suffixes: Iterable[str]) -> str:
    parts = urlsplit(value)
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme.lower() != "https" or not host:
        raise IntakeError("远程地址不是有效 HTTPS 地址")
    allowed = [str(item).lower().lstrip(".") for item in suffixes]
    if allowed and not any(host == suffix or host.endswith("." + suffix) for suffix in allowed):
        raise IntakeError(f"远程地址主机不在允许列表: {host}")
    return value


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_stem(value: str) -> str:
    value = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "-", value).strip("-._")
    return (value or "document")[:60]


def inspect_pdf(path: Path, config: dict[str, Any]) -> dict[str, Any]:
    info: dict[str, Any] = {"page_count": None, "has_text_layer": None, "warning": None}
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        info["page_count"] = len(reader.pages)
        sample_count = min(len(reader.pages), int(config["pdf_text_sample_pages"]))
        chars = 0
        for page in reader.pages[:sample_count]:
            chars += len(re.sub(r"\s+", "", page.extract_text() or ""))
        threshold = int(config["pdf_text_chars_per_page_threshold"]) * max(1, sample_count)
        info["has_text_layer"] = chars >= threshold
    except Exception as exc:
        info["warning"] = f"无法独立检查PDF页数/文本层: {type(exc).__name__}"
    return info


def prepare_documents(paths: list[Path], input_root: Path, config: dict[str, Any], ocr_mode: str) -> list[dict[str, Any]]:
    root = input_root.resolve(strict=True)
    allowed_extensions = {str(ext).lower() for ext in config["allowed_extensions"]}
    documents: list[dict[str, Any]] = []
    by_hash: dict[tuple[str, bool], dict[str, Any]] = {}
    for index, supplied in enumerate(paths, start=1):
        path = supplied.resolve(strict=True)
        if not path.is_file() or not is_within(path, root):
            raise IntakeError(f"输入文件不在允许目录内: {supplied.name}")
        suffix = path.suffix.lower()
        if suffix not in allowed_extensions:
            raise IntakeError(f"不支持的文件类型: {supplied.name}")
        size = path.stat().st_size
        if size <= 0 or size > int(config["max_file_bytes"]):
            raise IntakeError(f"文件为空或超过大小限制: {supplied.name}")
        digest = sha256_file(path)
        pdf_info = inspect_pdf(path, config) if suffix == ".pdf" else {"page_count": None, "has_text_layer": None, "warning": None}
        if ocr_mode == "on":
            is_ocr = True
        elif ocr_mode == "off":
            is_ocr = False
        elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
            is_ocr = True
        elif suffix == ".pdf":
            is_ocr = not bool(pdf_info["has_text_layer"])
        else:
            is_ocr = False
        duplicate_key = (digest, is_ocr)
        if duplicate_key in by_hash:
            by_hash[duplicate_key]["duplicate_source_names"].append(path.name)
            continue
        document_id = f"{index:03d}-{safe_stem(path.stem)}-{digest[:8]}"
        api_name = f"{document_id}{suffix}"
        document = {
            "document_id": document_id,
            "source_name": path.name,
            "source_relative_path": path.relative_to(root).as_posix(),
            "source_path": path,
            "api_name": api_name,
            "sha256": digest,
            "size_bytes": size,
            "extension": suffix,
            "ocr_requested": is_ocr,
            "expected_page_count": pdf_info["page_count"],
            "preflight_warning": pdf_info["warning"],
            "duplicate_source_names": [],
        }
        documents.append(document)
        by_hash[duplicate_key] = document
    return documents


def chunks(items: list[Any], size: int) -> Iterable[list[Any]]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


class MinerUClient:
    def __init__(self, token: str, config: dict[str, Any]):
        try:
            import requests  # type: ignore
        except ImportError as exc:
            raise IntakeError("缺少 requests 依赖，请安装 requests>=2.31") from exc
        self.requests = requests
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
        self.config = config
        self.base = str(config["api_base_url"]).rstrip("/")

    def _json(self, response: Any, operation: str) -> dict[str, Any]:
        try:
            payload = response.json()
        except Exception as exc:
            raise IntakeError(f"{operation}返回非JSON响应，HTTP {response.status_code}") from exc
        if response.status_code >= 400:
            message = payload.get("msg") or payload.get("message") or f"HTTP {response.status_code}"
            raise IntakeError(f"{operation}失败: {message}")
        code = payload.get("code")
        if code not in (None, 0, "0"):
            raise IntakeError(f"{operation}失败: {payload.get('msg') or payload.get('message') or code}")
        return payload

    def create_batch(self, documents: list[dict[str, Any]]) -> tuple[str, list[str]]:
        body = {
            "files": [{"name": doc["api_name"], "data_id": doc["document_id"], "is_ocr": doc["ocr_requested"]} for doc in documents],
            "model_version": self.config["model_version"],
            "language": self.config["language"],
            "enable_table": bool(self.config["enable_table"]),
            "enable_formula": bool(self.config["enable_formula"]),
        }
        try:
            response = self.session.post(
                f"{self.base}/file-urls/batch",
                json=body,
                timeout=int(self.config["request_timeout_seconds"]),
            )
        except Exception as exc:
            raise IntakeError(f"申请上传地址失败: {type(exc).__name__}") from exc
        payload = self._json(response, "申请上传地址")
        data = payload.get("data") or {}
        batch_id = data.get("batch_id")
        urls = data.get("file_urls") or []
        if not batch_id or len(urls) != len(documents):
            raise IntakeError("申请上传地址返回缺少batch_id或地址数量不匹配")
        return str(batch_id), [str(url) for url in urls]

    def upload(self, url: str, path: Path) -> None:
        validate_remote_url(url, self.config["allowed_url_host_suffixes"])
        last_error = ""
        for attempt in range(3):
            try:
                with path.open("rb") as handle:
                    response = self.requests.put(url, data=handle, timeout=int(self.config["upload_timeout_seconds"]))
                if response.status_code < 400:
                    return
                last_error = f"HTTP {response.status_code}"
            except Exception as exc:
                last_error = type(exc).__name__
            if attempt < 2:
                time.sleep(1 + attempt)
        raise IntakeError(f"上传文件失败 ({sanitize_url(url)}): {last_error}")

    def poll_batch(self, batch_id: str, expected: int) -> list[dict[str, Any]]:
        deadline = time.monotonic() + int(self.config["poll_timeout_seconds"])
        url = f"{self.base}/extract-results/batch/{batch_id}"
        while time.monotonic() < deadline:
            try:
                response = self.session.get(url, timeout=int(self.config["request_timeout_seconds"]))
                payload = self._json(response, "查询解析结果")
            except IntakeError:
                raise
            except Exception as exc:
                raise IntakeError(f"查询解析结果失败: {type(exc).__name__}") from exc
            data = payload.get("data") or {}
            results = data.get("extract_result") or data.get("extract_results") or []
            if results:
                terminal = {"done", "failed"}
                states = {str(item.get("state", "")).lower() for item in results}
                if len(results) >= expected and states and states.issubset(terminal):
                    return list(results)
            time.sleep(int(self.config["poll_interval_seconds"]))
        raise IntakeError(f"MinerU解析超时，batch_id={batch_id}")

    def download(self, url: str, target: Path) -> None:
        validate_remote_url(url, self.config["allowed_url_host_suffixes"])
        limit = int(self.config["max_extracted_bytes"])
        try:
            with self.requests.get(url, stream=True, timeout=int(self.config["upload_timeout_seconds"])) as response:
                if response.status_code >= 400:
                    raise IntakeError(f"下载解析结果失败: HTTP {response.status_code}")
                total = 0
                with target.open("wb") as handle:
                    for block in response.iter_content(chunk_size=1024 * 1024):
                        if not block:
                            continue
                        total += len(block)
                        if total > limit:
                            raise IntakeError("解析结果ZIP超过允许大小")
                        handle.write(block)
        except IntakeError:
            if target.exists():
                target.unlink()
            raise
        except Exception as exc:
            if target.exists():
                target.unlink()
            raise IntakeError(f"下载解析结果失败 ({sanitize_url(url)}): {type(exc).__name__}") from exc


def safe_extract_zip(zip_path: Path, destination: Path, max_bytes: int) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    total = 0
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                member = Path(info.filename.replace("\\", "/"))
                if member.is_absolute() or ".." in member.parts:
                    raise IntakeError("解析结果ZIP包含越界路径")
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    raise IntakeError("解析结果ZIP包含符号链接")
                total += int(info.file_size)
                if total > max_bytes:
                    raise IntakeError("解析结果ZIP解压后超过大小限制")
                target = (root / member).resolve()
                if not is_within(target, root):
                    raise IntakeError("解析结果ZIP目标路径越界")
            archive.extractall(root)
    except zipfile.BadZipFile as exc:
        raise IntakeError("解析结果不是有效ZIP文件") from exc


def find_output_file(root: Path, pattern: str, exclude: str | None = None) -> Path | None:
    candidates = sorted(root.rglob(pattern), key=lambda item: (len(item.parts), item.name))
    if exclude:
        candidates = [item for item in candidates if exclude not in item.name]
    return candidates[0] if candidates else None


def collect_text(value: Any) -> list[str]:
    texts: list[str] = []
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned:
            texts.append(cleaned)
    elif isinstance(value, list):
        for item in value:
            texts.extend(collect_text(item))
    elif isinstance(value, dict):
        preferred = ("text", "content", "table_body", "html", "caption", "footnote")
        used = False
        for key in preferred:
            if key in value:
                texts.extend(collect_text(value[key]))
                used = True
        if not used:
            for item in value.values():
                texts.extend(collect_text(item))
    return texts


def page_map_from_content_list(payload: Any) -> dict[int, list[str]]:
    pages: dict[int, list[str]] = defaultdict(list)

    def visit(value: Any, inherited_page: int | None = None) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item, inherited_page)
            return
        if not isinstance(value, dict):
            return
        raw_page = value.get("page_idx", value.get("page_index", value.get("page_no", inherited_page)))
        try:
            page = int(raw_page) if raw_page is not None else inherited_page
        except (TypeError, ValueError):
            page = inherited_page
        block_keys = {"text", "content", "table_body", "html", "caption", "footnote"}
        if page is not None and block_keys.intersection(value):
            for text in collect_text({key: value[key] for key in block_keys if key in value}):
                if text not in pages[page]:
                    pages[page].append(text)
        for key, item in value.items():
            if key not in block_keys and isinstance(item, (list, dict)):
                visit(item, page)

    visit(payload)
    return dict(sorted(pages.items()))


def write_page_indexed(path: Path, source_name: str, document_id: str, pages: dict[int, list[str]]) -> None:
    lines = [f"# {source_name}", "", f"- document_id: `{document_id}`", "- 说明：页码由 MinerU `content_list.json` 的零基索引加 1 生成；引用前须回看原件。", ""]
    for page_index, texts in pages.items():
        lines.extend([f"## 第 {page_index + 1} 页", "", "\n\n".join(texts).strip() or "[未识别到正文]", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def assess_output(document: dict[str, Any], extracted_root: Path, output_root: Path, config: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    full_md = find_output_file(extracted_root, "full.md")
    content_list = find_output_file(extracted_root, "*content_list.json", exclude="_v2") or find_output_file(extracted_root, "*content_list.json")
    middle_json = find_output_file(extracted_root, "*middle.json")
    if not full_md:
        errors.append("缺少full.md")
    if not content_list:
        errors.append("缺少content_list.json")
    pages: dict[int, list[str]] = {}
    if content_list:
        try:
            payload = json.loads(content_list.read_text(encoding="utf-8"))
            pages = page_map_from_content_list(payload)
        except Exception as exc:
            errors.append(f"content_list.json无法解析: {type(exc).__name__}")
    if not pages:
        errors.append("没有可用的页码锚点或文本")
    page_count = max(pages) + 1 if pages else 0
    expected = document.get("expected_page_count")
    if expected is not None and page_count and int(expected) != page_count:
        errors.append(f"解析页数{page_count}与原PDF页数{expected}不一致")
    elif document["extension"] == ".pdf" and expected is None:
        warnings.append("PDF页数未能独立核对")
    if document.get("preflight_warning"):
        warnings.append(document["preflight_warning"])
    if pages:
        minimum = int(config["minimum_page_text_chars"])
        short_pages = [index + 1 for index, texts in pages.items() if len(re.sub(r"\s+", "", "".join(texts))) < minimum]
        ratio = len(short_pages) / max(1, page_count)
        if ratio > float(config["maximum_empty_page_ratio"]):
            warnings.append(f"空白或极短页比例{ratio:.1%}超过阈值，页码: {short_pages[:20]}")
    page_indexed = extracted_root.parent / "page-indexed.md"
    if pages:
        write_page_indexed(page_indexed, document["source_name"], document["document_id"], pages)
    status = "FAIL" if errors else ("WARN" if warnings else "PASS")

    def relative(path: Path | None) -> str | None:
        return path.relative_to(output_root).as_posix() if path else None

    return {
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "expected_page_count": expected,
        "parsed_page_count": page_count,
        "full_markdown_path": relative(full_md),
        "content_list_path": relative(content_list),
        "middle_json_path": relative(middle_json),
        "page_indexed_path": relative(page_indexed) if pages else None,
    }


def make_public_document(document: dict[str, Any], batch_id: str | None, state: str, qa: dict[str, Any] | None = None, error: str | None = None) -> dict[str, Any]:
    result = {key: document[key] for key in (
        "document_id", "source_name", "source_relative_path", "sha256", "size_bytes",
        "extension", "ocr_requested", "expected_page_count", "duplicate_source_names"
    )}
    result.update({"batch_id": batch_id, "state": state, "qa": qa, "error": error})
    return result


def write_reports(output_root: Path, public_documents: list[dict[str, Any]], config: dict[str, Any]) -> str:
    qa_statuses = [doc["qa"]["status"] for doc in public_documents if doc.get("qa")]
    if any(doc["state"] == "failed" or doc.get("error") for doc in public_documents) or "FAIL" in qa_statuses:
        overall = "FAIL"
    elif "WARN" in qa_statuses:
        overall = "WARN"
    else:
        overall = "PASS"
    profile = {key: config[key] for key in ("api_base_url", "model_version", "language", "enable_table", "enable_formula")}
    report = {
        "schema_version": "1.0",
        "created_at": utc_now(),
        "status": overall,
        "api_mode": "mineru_precision_v4",
        "profile": profile,
        "documents": public_documents,
        "next_step": "OCR质量FAIL时停止自动审核；WARN时先人工复核；PASS后仍须核验关键字段原件。",
    }
    (output_root / "ingestion-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    qa_report = {
        "created_at": report["created_at"],
        "status": overall,
        "documents": [{"document_id": doc["document_id"], "source_name": doc["source_name"], "qa": doc.get("qa"), "error": doc.get("error")} for doc in public_documents],
        "critical_fields_always_verify": ["主体", "案号", "诉请", "金额", "日期", "账户", "财产权属", "否定性表述"],
    }
    (output_root / "ocr-quality-report.json").write_text(json.dumps(qa_report, ensure_ascii=False, indent=2), encoding="utf-8")
    combined = ["# 案件材料逐页OCR汇总", "", f"- OCR质量状态：`{overall}`", "- 本文件不能替代原件；引用关键事实前须记录原件核验状态。", ""]
    for doc in public_documents:
        qa = doc.get("qa") or {}
        page_path = qa.get("page_indexed_path")
        combined.extend(["---", "", f"# 文件：{doc['source_name']}", "", f"- document_id: `{doc['document_id']}`", f"- 质量状态：`{qa.get('status', 'FAIL')}`", ""])
        if page_path:
            page_text = (output_root / page_path).read_text(encoding="utf-8")
            combined.append(page_text)
        else:
            combined.append("[无可用逐页文本]")
        combined.append("")
    (output_root / "combined-page-indexed.md").write_text("\n".join(combined), encoding="utf-8")
    return overall


def reusable_existing_result(
    output_root: Path,
    documents: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    report_path = output_root / "ingestion-result.json"
    if not report_path.is_file():
        return None
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if report.get("status") not in {"PASS", "WARN"}:
        return None
    profile = report.get("profile") or {}
    expected_profile = {
        key: config[key]
        for key in ("api_base_url", "model_version", "language", "enable_table", "enable_formula")
    }
    if profile != expected_profile:
        return None
    current_documents = sorted(
        (doc["sha256"], bool(doc["ocr_requested"]))
        for doc in documents
    )
    existing_documents = report.get("documents") or []
    previous_documents = sorted(
        (str(doc.get("sha256") or ""), bool(doc.get("ocr_requested")))
        for doc in existing_documents
        if isinstance(doc, dict)
    )
    if current_documents != previous_documents:
        return None
    for item in existing_documents:
        if not isinstance(item, dict) or item.get("state") != "done":
            return None
        qa = item.get("qa") or {}
        page_path = qa.get("page_indexed_path")
        if not page_path or not (output_root / str(page_path)).is_file():
            return None
    return report


def run_ingestion(args: argparse.Namespace, config: dict[str, Any]) -> int:
    documents = prepare_documents(args.files, args.input_root, config, args.ocr)
    if not documents:
        raise IntakeError("未提供待处理文件")
    output_root = args.output_dir.resolve()
    if output_root.exists() and any(output_root.iterdir()):
        reused = reusable_existing_result(output_root, documents, config)
        if reused is not None:
            print(json.dumps({
                "status": reused["status"],
                "documents": len(reused.get("documents") or []),
                "output_dir": output_root.name,
                "report": "ingestion-result.json",
                "reused": True,
            }, ensure_ascii=False, indent=2))
            return 0
        raise IntakeError("输出目录非空；请使用新的案件目录，避免旧解析结果混入")
    token, _ = get_token()
    if not token:
        raise IntakeError("当前进程未读取到MINERU_API_TOKEN或MINERU_TOKEN")
    output_root.mkdir(parents=True, exist_ok=True)
    client = MinerUClient(token, config)
    public_documents: list[dict[str, Any]] = []
    for batch_documents in chunks(documents, int(config["batch_size"])):
        batch_id: str | None = None
        try:
            batch_id, upload_urls = client.create_batch(batch_documents)
            workers = min(
                int(config["parallel_upload_workers"]),
                len(batch_documents),
            )
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(client.upload, upload_url, document["source_path"])
                    for document, upload_url in zip(batch_documents, upload_urls)
                ]
                for future in futures:
                    future.result()
            results = client.poll_batch(batch_id, len(batch_documents))
            by_name = {str(item.get("file_name") or item.get("name") or ""): item for item in results}
            by_data_id = {str(item.get("data_id") or ""): item for item in results}
            for document in batch_documents:
                result = by_name.get(document["api_name"]) or by_data_id.get(document["document_id"])
                if not result:
                    public_documents.append(make_public_document(document, batch_id, "failed", error="解析结果中未找到该文件"))
                    continue
                state = str(result.get("state", "failed")).lower()
                if state != "done":
                    message = result.get("err_msg") or result.get("error") or "MinerU解析失败"
                    public_documents.append(make_public_document(document, batch_id, "failed", error=sanitize_error(message)))
                    continue
                zip_url = result.get("full_zip_url")
                if not zip_url:
                    public_documents.append(make_public_document(document, batch_id, "failed", error="完成结果缺少full_zip_url"))
                    continue
                document_root = output_root / "documents" / document["document_id"]
                extracted_root = document_root / "mineru-output"
                document_root.mkdir(parents=True, exist_ok=True)
                zip_path = document_root / "mineru-result.zip.part"
                client.download(str(zip_url), zip_path)
                safe_extract_zip(zip_path, extracted_root, int(config["max_extracted_bytes"]))
                zip_path.unlink(missing_ok=True)
                qa = assess_output(document, extracted_root, output_root, config)
                public_documents.append(make_public_document(document, batch_id, "done", qa=qa))
        except IntakeError as exc:
            for document in batch_documents:
                if not any(item["document_id"] == document["document_id"] for item in public_documents):
                    public_documents.append(make_public_document(document, batch_id, "failed", error=sanitize_error(exc)))
    overall = write_reports(output_root, public_documents, config)
    print(json.dumps({
        "status": overall,
        "documents": len(public_documents),
        "output_dir": output_root.name,
        "report": "ingestion-result.json",
    }, ensure_ascii=False, indent=2))
    return 0 if overall in {"PASS", "WARN"} else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="诉责险材料MinerU接入与OCR质量闸门")
    parser.add_argument("files", nargs="*", type=Path, help="待处理的PDF、图片或Office文件")
    parser.add_argument("--input-root", type=Path, default=Path.cwd(), help="允许读取的材料根目录")
    parser.add_argument("--output-dir", type=Path, default=Path("mineru-output"), help="解析结果目录")
    parser.add_argument("--parameters", type=Path, help="OCR参数JSON")
    parser.add_argument("--ocr", choices=("auto", "on", "off"), default="auto")
    parser.add_argument("--check-config", action="store_true", help="仅检查配置和依赖，不调用API")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        config = load_config(args.parameters)
        if args.check_config:
            token, source = get_token()
            try:
                import requests  # noqa: F401
                requests_available = True
            except ImportError:
                requests_available = False
            print(json.dumps({
                "token_configured": bool(token),
                "token_source": source,
                "requests_available": requests_available,
                "api_base_url": config["api_base_url"],
                "model_version": config["model_version"],
                "batch_size": config["batch_size"],
                "parallel_upload_workers": config["parallel_upload_workers"],
            }, ensure_ascii=False, indent=2))
            return 0 if token and requests_available else 2
        return run_ingestion(args, config)
    except (IntakeError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
