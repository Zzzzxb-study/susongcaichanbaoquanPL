# Underwriting Report PDF Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a validated A4 PDF for every formal underwriting report, with Markdown, HTML, and PDF filenames derived from the registered `case-meta.json.project_name` and review version.

**Architecture:** Add a small report-output module as the single source of truth for formal filenames and metadata registration. Add a PDF exporter that validates the registered HTML filename, prints it locally through Edge or Chrome, validates the resulting PDF with `pypdf`, and atomically publishes it. Keep `review-result-vNNN.json` unchanged for machine consumers.

**Tech Stack:** Python 3.10+, standard library, `pypdf`, Microsoft Edge or Google Chrome headless printing, HTML/CSS print styles, Poppler for visual verification.

---

## File structure

- Create `litigation-preservation-underwriting/scripts/report_outputs.py` for registered report naming, metadata lookup, and atomic `case-meta.json` updates.
- Create `litigation-preservation-underwriting/scripts/test_report_outputs.py` for deterministic naming and metadata tests.
- Create `litigation-preservation-underwriting/scripts/export_report_pdf.py` for browser discovery, local HTML printing, PDF validation, and result reporting.
- Create `litigation-preservation-underwriting/scripts/test_report_pdf_export.py` for exporter unit tests with an injected fake browser runner.
- Modify `litigation-preservation-underwriting/assets/report-template.html` for A4 print layout.
- Modify `litigation-preservation-underwriting/SKILL.md`, `agents/openai.yaml`, `references/input-output-schema.md`, `references/case-project-management-and-feishu.md`, and `README.md` for the required PDF workflow and registered naming rule.
- Migrate the local South Nantong case's Markdown and HTML filenames and add `latest_report_pdf` to its `case-meta.json`; keep all `案件项目/` artifacts out of Git because the directory is ignored.
- Do not modify `manage_case_project.py` or `test_case_project_management.py`; preserve the user's existing uncommitted amount-label fix.

### Task 1: Registered report naming and metadata

**Files:**
- Create: `litigation-preservation-underwriting/scripts/report_outputs.py`
- Create: `litigation-preservation-underwriting/scripts/test_report_outputs.py`

- [ ] **Step 1: Write the failing naming tests**

Create tests that load the module by file path and assert the registered South Nantong filenames, strict version validation, metadata discovery, mismatch rejection, and latest-output registration:

```python
class ReportOutputTests(unittest.TestCase):
    def test_formal_report_names_use_registered_project_name(self) -> None:
        meta = {"project_name": "20000101-90001-示例申请人甲公司-1234万元"}
        self.assertEqual(
            MODULE.formal_report_name(meta, "v001", ".pdf"),
            "20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.pdf",
        )

    def test_version_must_use_three_digits(self) -> None:
        with self.assertRaises(ValueError):
            MODULE.validate_version("v1")

    def test_register_latest_outputs_updates_only_matching_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "20000101-90001-示例申请人甲公司-1234万元"
            report_dir = project / "04-审核报告"
            report_dir.mkdir(parents=True)
            meta_path = project / "case-meta.json"
            meta_path.write_text(json.dumps({
                "project_name": project.name,
                "latest_review_version": "v001",
            }, ensure_ascii=False), encoding="utf-8")
            html = report_dir / MODULE.formal_report_name({"project_name": project.name}, "v001", ".html")
            pdf = report_dir / MODULE.formal_report_name({"project_name": project.name}, "v001", ".pdf")
            html.write_text("<html></html>", encoding="utf-8")
            pdf.write_bytes(b"pdf")
            updated = MODULE.register_latest_outputs(meta_path, "v001", {"html": html, "pdf": pdf})
            self.assertTrue(updated)
            saved = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["latest_report_pdf"], f"04-审核报告/{pdf.name}")
```

- [ ] **Step 2: Run the naming tests and verify they fail**

Run:

```powershell
python litigation-preservation-underwriting/scripts/test_report_outputs.py
```

Expected: import or attribute failure because `report_outputs.py` does not exist.

- [ ] **Step 3: Implement the naming module**

Implement these public functions:

```python
VERSION_PATTERN = re.compile(r"^v\d{3}$")
FORMAL_EXTENSIONS = {".md", ".html", ".pdf"}

def validate_version(version: str) -> str:
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError("审核版本必须符合vNNN，例如v001")
    return version

def load_case_meta(meta_path: Path) -> dict[str, Any]:
    value = json.loads(meta_path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("case-meta.json顶层必须为对象")
    project_name = str(value.get("project_name") or "").strip()
    if not project_name:
        raise ValueError("case-meta.json缺少project_name")
    if Path(project_name).name != project_name:
        raise ValueError("project_name不得包含路径分隔符")
    return value

def formal_report_name(metadata: dict[str, Any], version: str, extension: str) -> str:
    validate_version(version)
    suffix = extension.lower()
    if suffix not in FORMAL_EXTENSIONS:
        raise ValueError("正式报告扩展名只允许.md、.html或.pdf")
    project_name = str(metadata.get("project_name") or "").strip()
    if not project_name:
        raise ValueError("登记信息缺少project_name")
    return f"{project_name}-诉责险审核报告-{version}{suffix}"

def find_case_meta(start: Path) -> Path:
    resolved = start.resolve()
    current = resolved.parent if resolved.is_file() else resolved
    for folder in (current, *current.parents):
        candidate = folder / "case-meta.json"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("未找到case-meta.json")

def version_from_html_name(html_path: Path, metadata: dict[str, Any]) -> str:
    prefix = f"{metadata['project_name']}-诉责险审核报告-"
    if not html_path.name.startswith(prefix) or html_path.suffix.lower() != ".html":
        raise ValueError(f"HTML文件名与登记信息不一致，必须以{prefix}开头")
    version = html_path.stem.removeprefix(prefix)
    validate_version(version)
    expected = formal_report_name(metadata, version, ".html")
    if html_path.name != expected:
        raise ValueError(f"HTML文件名与登记信息不一致，期望：{expected}")
    return version
```

Add `register_latest_outputs(meta_path, version, outputs)` that validates every supplied path against `formal_report_name`, stores paths relative to the project directory with forward slashes, updates only when `latest_review_version` is empty or equals the supplied version, and writes through a sibling temporary JSON followed by `os.replace`.

- [ ] **Step 4: Run the naming tests and verify they pass**

Run the same test command.

Expected: all tests report `OK`.

- [ ] **Step 5: Commit the naming module**

Stage only the two new files and commit:

```powershell
git add -- litigation-preservation-underwriting/scripts/report_outputs.py litigation-preservation-underwriting/scripts/test_report_outputs.py
git commit -m "feat: derive report names from case registry"
```

### Task 2: Local HTML to validated PDF export

**Files:**
- Create: `litigation-preservation-underwriting/scripts/export_report_pdf.py`
- Create: `litigation-preservation-underwriting/scripts/test_report_pdf_export.py`

- [ ] **Step 1: Write failing exporter tests**

Cover explicit browser paths, environment priority, common Windows browser paths, missing browser, default overwrite protection, failed browser execution, invalid PDF rejection, expected-text rejection, atomic publication, JSON output, and metadata registration. Use `pypdf.PdfWriter().add_blank_page(width=595, height=842)` in the fake runner to generate a structurally valid PDF.

The core integration test must use an injected runner:

```python
def fake_runner(browser: Path, html: Path, output: Path, user_data_dir: Path, timeout: int) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    with output.open("wb") as stream:
        writer.write(stream)

result = MODULE.export_report(
    html_path=html,
    browser_path=Path("fake-browser.exe"),
    output_dir=None,
    overwrite=False,
    timeout_seconds=30,
    expected_texts=[],
    runner=fake_runner,
)
self.assertEqual(result["status"], "PASS")
self.assertEqual(Path(result["output"]).name, expected_pdf_name)
```

- [ ] **Step 2: Run exporter tests and verify they fail**

Run:

```powershell
python litigation-preservation-underwriting/scripts/test_report_pdf_export.py
```

Expected: import or attribute failure because the exporter does not exist.

- [ ] **Step 3: Implement browser discovery**

Implement `discover_browser(explicit=None, environ=None)` with this order:

1. explicit `--browser-path`;
2. `REPORT_PDF_BROWSER`;
3. Edge under `ProgramFiles(x86)`, `ProgramFiles`, and `LOCALAPPDATA`;
4. Chrome under the same roots;
5. `shutil.which` for `msedge`, `chrome`, `chromium`, and `chromium-browser`.

Every candidate must resolve to an existing file or a command found by `shutil.which`; otherwise raise `FileNotFoundError` with a `--browser-path` instruction.

- [ ] **Step 4: Implement printing, validation, and atomic publication**

Use a dedicated runner with this command shape:

```python
command = [
    str(browser),
    "--headless=new",
    "--disable-gpu",
    "--disable-extensions",
    "--disable-background-networking",
    f"--user-data-dir={user_data_dir}",
    f"--print-to-pdf={output}",
    "--no-pdf-header-footer",
    "--print-to-pdf-no-header",
    html.resolve().as_uri(),
]
subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
```

`export_report` must:

- require a local existing `.html` file;
- load the case metadata and validate the HTML filename through `report_outputs`;
- derive the PDF name from `project_name` and version;
- reject an existing target unless `overwrite=True`;
- print to a unique `.tmp.pdf` in the output directory;
- use a temporary browser profile;
- reopen the temporary PDF with `PdfReader` and require at least one page;
- extract text and require every `--expect-text` value;
- atomically replace the final PDF only after validation;
- remove temporary output on every failure;
- update matching latest report paths through `register_latest_outputs`;
- return a dictionary containing `status`, `case_id`, `version`, `output`, `page_count`, `browser`, and `metadata_updated`.

- [ ] **Step 5: Add the command-line interface**

Support:

```text
HTML_PATH
--case-meta PATH
--output-dir PATH
--browser-path PATH
--timeout-seconds 60
--expect-text TEXT
--overwrite
--json
```

Return exit code `0` only after PDF validation. Return exit code `1` with a concise Chinese error and no formal PDF on failure.

- [ ] **Step 6: Run exporter tests and verify they pass**

Run the exporter and naming tests.

Expected: both suites report `OK`.

- [ ] **Step 7: Commit the exporter**

```powershell
git add -- litigation-preservation-underwriting/scripts/export_report_pdf.py litigation-preservation-underwriting/scripts/test_report_pdf_export.py
git commit -m "feat: export validated underwriting report PDFs"
```

### Task 3: Print layout and Skill workflow

**Files:**
- Modify: `litigation-preservation-underwriting/assets/report-template.html`
- Modify: `litigation-preservation-underwriting/SKILL.md`
- Modify: `litigation-preservation-underwriting/agents/openai.yaml`
- Modify: `litigation-preservation-underwriting/references/input-output-schema.md`
- Modify: `litigation-preservation-underwriting/references/case-project-management-and-feishu.md`
- Modify: `README.md`

- [ ] **Step 1: Add A4 print CSS**

Replace the current print block with rules equivalent to:

```css
@page { size: A4; margin: 12mm 10mm 14mm; }
@media print {
  html, body { background: #fff; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  body { font-size: 11px; line-height: 1.55; }
  main { width: 100%; margin: 0; border: 0; box-shadow: none; }
  header { padding: 18px 22px; }
  section { padding: 16px 22px; break-inside: auto; }
  footer { padding: 14px 22px; }
  thead { display: table-header-group; }
  tfoot { display: table-footer-group; }
  tr, .card, .reason { break-inside: avoid; page-break-inside: avoid; }
  table { break-inside: auto; table-layout: fixed; }
  th, td { padding: 6px 7px; overflow-wrap: anywhere; word-break: break-word; }
  a, code, .placeholder { overflow-wrap: anywhere; word-break: break-word; }
}
```

Do not apply `break-inside: avoid` to an entire section or table.

- [ ] **Step 2: Update the Skill's mandatory output workflow**

Add the registered naming formula and PDF command to `SKILL.md`. Require HTML and PDF for every formal report, require structural and visual verification, and state that a PDF failure preserves the HTML and sets an explicit failure status rather than changing the underwriting conclusion.

- [ ] **Step 3: Update the schema and project-management references**

Document:

- `project_name-诉责险审核报告-vNNN.md|html|pdf` for formal deliverables;
- unchanged `review-result-vNNN.json` for machine input;
- `latest_report_markdown`, `latest_report_html`, `latest_report_pdf`, and `latest_review_result` metadata fields;
- historical reports are not renamed after applicant or amount changes;
- the tracking table's latest report link should prefer PDF when an approved internal file URL exists and otherwise retain HTML.

- [ ] **Step 4: Update README and OpenAI metadata**

Add PDF output to the capability list, directory tree, quick-start command, output list, validation instructions, and default prompt. State the Edge or Chrome requirement without adding a new Python dependency.

- [ ] **Step 5: Run text-level checks**

Run:

```powershell
rg -n "project_name|诉责险审核报告|latest_report_pdf|export_report_pdf|PDF导出失败" README.md litigation-preservation-underwriting
```

Expected: naming and failure semantics appear in the Skill, schema, project-management reference, README, and exporter.

- [ ] **Step 6: Commit the template and documentation**

Stage the six listed files only and commit:

```powershell
git add -- litigation-preservation-underwriting/assets/report-template.html litigation-preservation-underwriting/SKILL.md litigation-preservation-underwriting/agents/openai.yaml litigation-preservation-underwriting/references/input-output-schema.md litigation-preservation-underwriting/references/case-project-management-and-feishu.md README.md
git commit -m "docs: require registered PDF underwriting reports"
```

### Task 4: Migrate and export the South Nantong case

**Files:**
- Modify locally: `案件项目/20000101-90001-示例申请人甲公司-1234万元/case-meta.json`
- Rename locally: the `v001` Markdown and HTML under `04-审核报告`
- Create locally: the registered `v001` PDF under `04-审核报告`
- Create temporary QA renders under `tmp/pdfs/`

- [ ] **Step 1: Verify exact source and target paths**

Resolve the project directory, confirm `case-meta.json.project_name`, confirm the source Markdown and HTML exist, and confirm none of the three registered target names exists. Stop if any resolved path leaves the project directory.

- [ ] **Step 2: Add print CSS to the current case HTML**

Apply the same A4 print rules used in the asset template before renaming the HTML, because the existing case report contains its own inline CSS snapshot.

- [ ] **Step 3: Rename the current formal reports**

Rename:

```text
underwriting-review-v001.md
underwriting-review-v001.html
```

to the registered Markdown and HTML names. Leave `review-result-v001.json` unchanged.

- [ ] **Step 4: Mark the PDF artifact operation and generate the PDF**

Immediately before the first PDF generation command, run the PDF skill artifact marker exactly once with `operation-kind create`, expected output count `1`, and format `pdf`. Then run:

```powershell
python litigation-preservation-underwriting/scripts/export_report_pdf.py `
  "案件项目/20000101-90001-示例申请人甲公司-1234万元/04-审核报告/20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.html" `
  --expect-text "SZX-20000101-90001" `
  --expect-text "补件后审" `
  --expect-text "严格限制类" `
  --expect-text "待核实" `
  --json
```

Expected: `status` is `PASS`, page count is positive, and metadata is updated.

- [ ] **Step 5: Render and inspect every PDF page**

Use bundled or system Poppler:

```powershell
pdftoppm -png -r 140 "<registered-pdf>" "tmp/pdfs/nantong-v001"
```

Inspect all rendered pages. Require no clipped table columns, overlapping text, black boxes, unreadable Chinese, anomalous blank pages, or orphaned headings. If defects exist, update CSS, re-export with `--overwrite`, and repeat the full render inspection.

- [ ] **Step 6: Verify report and metadata consistency**

Check that Markdown, HTML, PDF, and `case-meta.json` use the registered project name and `v001`; confirm the PDF contains the same case ID, conclusion, business category, and treaty status as the HTML.

### Task 5: Full validation and GitHub delivery

**Files:**
- Validate all modified Skill files and new tests.
- Do not stage ignored case materials, PDF output, `tmp/pdfs`, or the user's pre-existing changes unless explicitly requested.

- [ ] **Step 1: Run all offline tests**

Run each `litigation-preservation-underwriting/scripts/test_*.py` file with Python. Expected: every suite exits `0` and reports `OK`.

- [ ] **Step 2: Validate the Skill package**

Run:

```powershell
python C:/Users/hp/.codex/skills/.system/skill-creator/scripts/quick_validate.py litigation-preservation-underwriting
```

Expected: the Skill is valid.

- [ ] **Step 3: Review the final diff and repository state**

Run `git diff --check`, review every changed line, and verify the user's `manage_case_project.py` and `test_case_project_management.py` changes remain unstaged and unmodified by this work.

- [ ] **Step 4: Commit the implementation plan and any remaining feature files**

Stage the implementation plan and only remaining PDF feature files. Commit with a focused message such as:

```powershell
git commit -m "feat: add PDF output to underwriting Skill"
```

- [ ] **Step 5: Push the current branch**

Push `agent/add-wrongful-preservation-risk-checks` to `origin` and verify the remote branch advances to the final commit.
