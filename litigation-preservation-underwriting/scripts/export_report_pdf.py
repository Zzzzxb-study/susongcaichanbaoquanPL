#!/usr/bin/env python3
"""Export a registered underwriting report HTML to a validated local PDF."""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from pypdf import PdfReader

from report_outputs import (
    find_case_meta,
    formal_report_name,
    load_case_meta,
    register_latest_outputs,
    version_from_html_name,
)


BrowserRunner = Callable[[Path, Path, Path, Path, int], None]


def _environment_value(environ: Mapping[str, str], key: str) -> str | None:
    """Read Windows environment variables without depending on key casing."""
    expected = key.upper()
    for name, value in environ.items():
        if name.upper() == expected:
            return value
    return None


def common_browser_paths(environ: Mapping[str, str]) -> list[Path]:
    """Return common Windows Edge and Chrome executable paths."""
    candidates: list[Path] = []
    roots = [
        _environment_value(environ, "ProgramFiles(x86)"),
        _environment_value(environ, "ProgramFiles"),
        _environment_value(environ, "LOCALAPPDATA"),
    ]
    for root_value in roots:
        if not root_value:
            continue
        root = Path(root_value)
        candidates.extend(
            [
                root / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                root / "Google" / "Chrome" / "Application" / "chrome.exe",
            ]
        )
    return candidates


def _resolve_candidate(value: Path | str | None, which: Callable[[str], str | None]) -> Path | None:
    if value is None or not str(value).strip():
        return None
    candidate = Path(str(value).strip()).expanduser()
    if candidate.is_file():
        return candidate.resolve()
    located = which(str(value).strip())
    return Path(located).resolve() if located else None


def discover_browser(
    explicit: Path | str | None = None,
    environ: Mapping[str, str] | None = None,
    common_candidates: Iterable[Path] | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> Path:
    """Find Edge or Chrome in deterministic priority order."""
    env = dict(os.environ if environ is None else environ)
    selected = _resolve_candidate(explicit, which)
    if explicit is not None:
        if selected:
            return selected
        raise FileNotFoundError(f"指定的浏览器不存在：{explicit}")

    selected = _resolve_candidate(_environment_value(env, "REPORT_PDF_BROWSER"), which)
    if selected:
        return selected

    paths = list(common_candidates) if common_candidates is not None else common_browser_paths(env)
    for candidate in paths:
        selected = _resolve_candidate(candidate, which)
        if selected:
            return selected

    for command in ("msedge", "chrome", "chromium", "chromium-browser"):
        selected = _resolve_candidate(command, which)
        if selected:
            return selected
    raise FileNotFoundError("未找到Microsoft Edge或Google Chrome，请使用--browser-path指定浏览器")


def run_browser(
    browser: Path,
    html_path: Path,
    output_path: Path,
    user_data_dir: Path,
    timeout_seconds: int,
) -> None:
    """Print a local HTML file through a Chromium browser."""
    command = [
        str(browser),
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-extensions",
        "--disable-background-networking",
        "--allow-file-access-from-files",
        "--run-all-compositor-stages-before-draw",
        f"--user-data-dir={user_data_dir}",
        f"--print-to-pdf={output_path}",
        "--no-pdf-header-footer",
        "--print-to-pdf-no-header",
        html_path.resolve().as_uri(),
    ]
    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"浏览器导出PDF超过{timeout_seconds}秒") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "浏览器异常退出").strip()
        raise RuntimeError(f"浏览器导出PDF失败：{detail[-1000:]}") from exc


def validate_pdf(pdf_path: Path, expected_texts: Sequence[str]) -> tuple[int, str]:
    """Require a readable, non-empty PDF and configured key text."""
    previous_logging_threshold = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        reader = PdfReader(str(pdf_path))
        page_count = len(reader.pages)
        if page_count < 1:
            raise ValueError("PDF没有页面")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"PDF结构无效：{type(exc).__name__}") from exc
    finally:
        logging.disable(previous_logging_threshold)
    missing = [item for item in expected_texts if item and item not in text]
    if missing:
        raise ValueError(f"PDF缺少关键文字：{', '.join(missing)}")
    return page_count, text


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def export_report(
    html_path: Path,
    case_meta_path: Path | None = None,
    output_dir: Path | None = None,
    browser_path: Path | None = None,
    overwrite: bool = False,
    timeout_seconds: int = 60,
    expected_texts: Sequence[str] | None = None,
    runner: BrowserRunner = run_browser,
) -> dict[str, Any]:
    """Export, validate, publish, and register one formal report PDF."""
    html = Path(html_path).resolve()
    if not html.is_file():
        raise FileNotFoundError(f"HTML审核报告不存在：{html}")
    if html.suffix.lower() != ".html":
        raise ValueError("输入文件必须是.html审核报告")
    if timeout_seconds < 1:
        raise ValueError("timeout-seconds必须大于0")

    meta_path = Path(case_meta_path).resolve() if case_meta_path else find_case_meta(html)
    if not meta_path.is_file():
        raise FileNotFoundError(f"案件登记文件不存在：{meta_path}")
    metadata = load_case_meta(meta_path)
    version = version_from_html_name(html, metadata)

    destination_dir = Path(output_dir).resolve() if output_dir else html.parent
    if not destination_dir.is_dir():
        raise FileNotFoundError(f"PDF输出目录不存在：{destination_dir}")
    target = destination_dir / formal_report_name(metadata, version, ".pdf")
    if target.exists() and not overwrite:
        raise FileExistsError(f"PDF已存在，拒绝覆盖：{target.name}")

    browser = discover_browser(explicit=browser_path)
    temporary_pdf = destination_dir / f"{target.stem}.{uuid.uuid4().hex}.tmp.pdf"
    expected = list(expected_texts or [])
    try:
        with tempfile.TemporaryDirectory(prefix="report-pdf-browser-") as profile:
            runner(browser, html, temporary_pdf, Path(profile), timeout_seconds)
        if not temporary_pdf.is_file() or temporary_pdf.stat().st_size == 0:
            raise ValueError("浏览器未生成有效PDF文件")
        page_count, _ = validate_pdf(temporary_pdf, expected)
        os.replace(temporary_pdf, target)
    finally:
        temporary_pdf.unlink(missing_ok=True)

    outputs: dict[str, Path] = {"html": html, "pdf": target}
    markdown = html.with_suffix(".md")
    if markdown.is_file():
        outputs["markdown"] = markdown
    metadata_updated = False
    if _inside(target, meta_path.parent):
        metadata_updated = register_latest_outputs(meta_path, version, outputs)

    return {
        "status": "PASS",
        "case_id": str(metadata.get("case_id") or ""),
        "version": version,
        "output": str(target),
        "page_count": page_count,
        "browser": str(browser),
        "metadata_updated": metadata_updated,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="将登记命名的诉责险HTML审核报告导出为PDF")
    parser.add_argument("html_path", type=Path)
    parser.add_argument("--case-meta", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--browser-path", type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    parser.add_argument("--expect-text", action="append", default=[])
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        result = export_report(
            html_path=args.html_path,
            case_meta_path=args.case_meta,
            output_dir=args.output_dir,
            browser_path=args.browser_path,
            overwrite=args.overwrite,
            timeout_seconds=args.timeout_seconds,
            expected_texts=args.expect_text,
        )
    except (OSError, ValueError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
        result = {"status": "FAIL", "error": str(exc)}
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"PDF导出失败：{exc}")
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"PDF已生成：{result['output']}（{result['page_count']}页）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
