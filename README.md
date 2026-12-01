# 诉讼财产保全责任保险智能审核

行业通用的诉责险案件审核 Skill：建立独立案件项目，优先通过 MinerU 解析 PDF、图片和 Office 材料，标准化民事案由，审核基础请求、保全金额与对象、错误保全责任路径及解除止损，并输出中文 Markdown、HTML、PDF 报告。

分析范围限于个案事实、证据、错误保全责任和可核验的风险缓释措施。

> 隐私说明：公开仓库只能包含合成样例。真实客户名称、案号、证据、完整日期金额组合和审核实例不得提交。

## 核心能力

- 一案一项目，使用不可变案件 ID；
- PDF 与图片默认优先送 MinerU，按 SHA-256 去重并复用相同解析结果；
- 一个批次提交案件材料，默认并发上传 4 个文件；
- 对解析结果执行 `PASS / WARN / FAIL` 质量闸门；
- **第〇步产品边界识别**：解封担保/反担保、执行担保、纯行为保全担保、证据保全担保不进入诉责险审核，直接输出退出说明（新增）；
- 标准化一般民事案由并保留原文、目录 ID 和证据页码；
- 重点核验超额保全与证据支持比例、既有担保覆盖、被申请人破产受理（《企业破产法》第19条）、基础案件A至D档与对方抗辩红队推演、权利基础被生效否定、案外人财产、法〔2024〕42号禁止保全清单、敏感标的（基本户/待售房产/控股权/出口货）及应解除未解除；
- **一票否决 11 项红线全量核验**（新增）：产品边界、欺诈串通、禁保财产、案外人错封、权利基础已否定、时效届满、伪装行为保全、严重超额拒不缩减、拒绝披露留痕、无差别冻结、主体不适格——已查实任一项且无法消除的，即使资料不全也直接输出“存在重大风险”；
- **保全标的 A/B/C/D 四级分级**（新增）：A 低损引导 / B 敏感控损 / C 高严重度专项（触发需专项复核）/ D 法定禁保（联动一票否决），同案多标的按最高级别定性；
- 支持否决情形三态核验（已排除/已发现/待核实锁定）、保证与除斥期间、被申请人经营敏感窗口、诉前30日期限预警、续封重审、知产专利评价不利、反诉扣减本诉责任额及长周期保全（≥24个月）累积风险提示；
- 疑似超额列明金额、比例和计算依据；
- 核心结论使用“超出产品边界，退出本产品路径”（新增）“证据不足，待补件”“存在重大风险”“需专项复核”“风险需缓释”或“暂未发现重大风险”，取用顺序：退出 > 已查实否决 > 补件 > 专项复核 > 缓释；
- 补件列明缺失材料、责任方和影响，重大风险列明事实线索、证据和风险成因；
- 在单案项目内输出同版本 JSON、Markdown、HTML 和 PDF。

## 目录

```text
litigation-preservation-underwriting/
├── SKILL.md
├── agents/openai.yaml
├── assets/report-template.html
├── references/
│   ├── underwriting-logic.md
│   ├── input-output-schema.md
│   ├── document-ingestion-and-ocr.md
│   ├── general-civil-causes-of-action-2026.md
│   ├── wrongful-preservation-risk-checklist.md
│   ├── case-law-and-loss-evidence.md
│   ├── source-guideline-review.md
│   ├── case-project-management.md
│   ├── report-format-spec.md
│   └── ocr-parameters.json
└── scripts/
    ├── manage_case_project.py
    ├── ingest_case_documents.py
    ├── review_case.py
    ├── report_outputs.py
    ├── export_report_pdf.py
    ├── check_report_format.py
    └── sample_case.json
```

## 快速开始

要求 Python 3.10 或更高版本。MinerU 解析需要环境变量 `MINERU_API_TOKEN`。

### 1. 建案

```powershell
python litigation-preservation-underwriting/scripts/manage_case_project.py create `
  --project-root "D:\诉责险\案件项目" `
  --received-date 2026-09-02 `
  --applicant "示例申请人" `
  --defendant "示例被申请人" `
  --cause "待识别" `
  --preservation-amount 200000 `
  --source "D:\收件\案件材料.zip"
```

项目命名为 `YYYYMMDD-NNNNN-申请人简称-首次保全金额`。原始材料、审核结果和历次报告分目录保存在各自案件项目内。

### 2. 解析

```powershell
python litigation-preservation-underwriting/scripts/ingest_case_documents.py `
  "案件项目\01-原始材料" `
  --input-root "案件项目\01-原始材料" `
  --output-dir "案件项目\02-OCR解析\mineru" `
  --parameters litigation-preservation-underwriting/references/ocr-parameters.json
```

相同文件哈希、OCR 模式和解析配置已存在且质量为 PASS/WARN 时直接复用；FAIL 不复用。

### 3. 审核

```powershell
python litigation-preservation-underwriting/scripts/review_case.py `
  "案件项目\03-结构化输入\case.json" `
  --causes-reference litigation-preservation-underwriting/references/general-civil-causes-of-action-2026.md `
  --project-dir "案件项目" `
  --version v001
```

审核结果写入单案目录的 `04-审核报告/review-result-v001.json`。

### 4. 报告与PDF

正式报告名称读取 `case-meta.json.project_name`：

```text
{project_name}-诉责险审核报告-vNNN.md
{project_name}-诉责险审核报告-vNNN.html
{project_name}-诉责险审核报告-vNNN.pdf
```

`export_report_pdf.py` 使用本机 Edge 或 Chrome 导出 PDF，并检查 PDF 结构、页数和关键文字。导出失败保留 HTML 并明确记录，不改变案件结论。

报告版式、命名、章节骨架、标签语义与列宽预算以 [references/report-format-spec.md](references/report-format-spec.md) 为准。生成 HTML 后先跑版式校验，未通过不得交付：

```text
python litigation-preservation-underwriting/scripts/check_report_format.py "<项目目录>/04-审核报告/{project_name}-诉责险审核报告-v001.html" --case-meta "<项目目录>/case-meta.json"
```

校验项：文件名与版本、章节顺序与编号、结论六档白名单、标签 `nowrap`、状态列宽（≥146px）、空单元格、`**` 与 `{{` 残留、打印媒体规则、fixed 表格 colgroup。返回 0 通过、1 不通过，加 `--json` 输出机器可读结果。

## 提速设计

1. 原始文件按哈希去重；
2. 相同解析结果直接复用；
3. 单案材料合并批次，文件并发上传；
4. 先做解析质量与关键资料早停；
5. 只读取当前审核步骤需要的参考文件；
6. 确定性规则先跑，模型只处理证据归纳和中文报告；
7. 复杂权属、重大不利变化、损害因果才进入专项人工复核。

## 验证

```powershell
python litigation-preservation-underwriting/scripts/test_ocr_intake.py
python litigation-preservation-underwriting/scripts/test_underwriting_risk_checks.py
python litigation-preservation-underwriting/scripts/test_case_project_management.py
python litigation-preservation-underwriting/scripts/test_report_outputs.py
python litigation-preservation-underwriting/scripts/test_report_pdf_export.py
python litigation-preservation-underwriting/scripts/test_check_report_format.py
```

## 数据边界

- MinerU 会把材料上传到其服务端；明确禁止云处理的材料不得上传；
- Token、签名 URL、原始材料和真实案件审核产物不得进入 Git；
- OCR 失败不得解释为“材料未记载”；
- 关键主体、案号、金额、日期、账户、财产权属和否定性表述必须回看原件；
