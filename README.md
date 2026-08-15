# 诉讼财产保全责任保险智能审核

这是一个面向财险公司诉讼财产保全责任保险业务的核保审核 Skill。项目把独立案件建档、审核跟踪、原始材料接入、OCR质量控制、民事案由判断、保全错误责任分析、超额保全双阈值、我司业务分类、2026年度合约摘要适用和承保风险分流组织成一套可执行流程。

> 隐私说明：本公开仓库中的申请人、被申请人、案件ID、日期和金额组合均为虚构演示数据，不对应任何真实客户或案件。

## 项目能力

- 支持 PDF、图片和 Office 案件材料接入；
- 使用不可变案件ID和“日期+编号+申请人简称+首次保全金额”建立独立案件项目；
- 提供可导入飞书多维表格的案件台账、审核记录和补件任务工作簿；
- 可生成无凭据同步载荷，并由OpenClaw飞书插件、飞书CLI或OpenAPI MCP幂等写入多维表格；
- PDF和图片默认优先通过 MinerU Precision API v4 生成全文、表格和页码证据；
- 对 OCR 结果执行 `PASS / WARN / FAIL` 质量闸门；
- 将一般民事诉讼案由标准化并映射到审核路径；
- 区分基础诉讼败诉与申请保全错误责任；
- 对疑似超额保全、基础诉讼结果恶化、案外人财产及应解除未解除执行四类专项核验；
- 对疑似超额保全采用“比例不超过5%且绝对额不超过50万元”的监控阈值，阈值内提示、任一越界要求纠正；
- 标记我司鼓励类、一般类、谨慎类、限制类或严格限制类业务，并列明全部命中项、主分类缘由及原指引冲突；
- 按核保指引摘要输出2026年度合约适用、合约除外、超过合约容量或待核实，并显示8000万元单一危险单位、50%自留、50%分出且最高4000万元、建设工程3500万元和合约外500万元提示限额；
- 定性识别保险人被诉路径和损失严重度，不预测律师服务费、赔款或期望理赔成本；
- 按五道核保闸门输出补件、拒保、专项案件复核、条件承保或承保建议；专项复核是中间处理状态，不是最终承保结论；
- 生成“结论摘要—核心发现—支撑明细”三层审核报告，按案件登记信息输出同版本Markdown、HTML和经验证PDF；
- 尚未出具的保单、保函不作为案件审核补件；实际公司权限、合约原文解释和分保确认由业务端另行掌握。

## 目录结构

```text
litigation-preservation-underwriting/
├── SKILL.md                         # Skill主流程
├── agents/openai.yaml               # Skill接口描述
├── assets/
│   ├── report-template.html         # 分层HTML审核报告模板
│   └── 诉责险案件审核跟踪表模板.xlsx # 飞书导入/本地跟踪模板
├── references/
│   ├── underwriting-logic.md        # 核保逻辑
│   ├── source-guideline-review.md  # 原核保指引复核
│   ├── company-business-classification-and-treaty-2026.md
│   ├── case-project-management-and-feishu.md
│   ├── feishu-cli-and-openclaw-sync.md
│   ├── case-law-and-loss-evidence.md
│   ├── general-civil-causes-of-action-2026.md
│   ├── wrongful-preservation-risk-checklist.md
│   ├── document-ingestion-and-ocr.md
│   ├── ocr-parameters.json
│   └── input-output-schema.md
└── scripts/
    ├── ingest_case_documents.py    # MinerU材料接入与OCR质量闸门
    ├── review_case.py               # 结构化案件自动筛查
    ├── manage_case_project.py       # 独立案件编号、建档和目录校验
    ├── report_outputs.py            # 登记信息驱动的正式报告命名和路径登记
    ├── export_report_pdf.py         # 使用Edge/Chrome导出并验证PDF
    ├── prepare_feishu_sync.py       # 生成飞书三表幂等同步载荷
    ├── test_ocr_intake.py           # 离线安全与质量测试
    ├── test_report_outputs.py
    ├── test_report_pdf_export.py
    ├── test_underwriting_risk_checks.py
    └── sample_case.json             # 示例案件
```

## 快速开始

### 1. 安装依赖

要求 Python 3.10 或更高版本：

```powershell
python -m pip install -r requirements.txt
```

### 2. 配置 MinerU

将 MinerU Token 配置到当前运行环境：

```powershell
$env:MINERU_API_TOKEN = "<your-token>"
```

检查配置时只会输出是否存在，不会显示 Token：

```powershell
python litigation-preservation-underwriting/scripts/ingest_case_documents.py `
  --check-config `
  --parameters litigation-preservation-underwriting/references/ocr-parameters.json
```

### 3. 接入案件材料

先创建独立案件项目：

```powershell
python litigation-preservation-underwriting/scripts/manage_case_project.py create `
  --received-date 2026-08-13 `
  --applicant 示例申请人甲 `
  --defendant 示例被申请人乙 `
  --cause 民间借贷纠纷 `
  --preservation-amount 310000 `
  --source .\案例\demo-case-materials
```

项目目录格式为 `YYYYMMDD-NNNNN-申请人简称-首次申请保全金额`，内部 `case_id` 为 `SZX-YYYYMMDD-NNNNN`。后续名称或金额变化不重命名目录，在元数据和台账中更新当前值。

审核完成后可生成飞书同步载荷：

```powershell
python litigation-preservation-underwriting/scripts/prepare_feishu_sync.py `
  .\案件项目\20000102-90002-示例申请人甲-31万元
```

配置OpenClaw飞书Base工具、飞书官方 `lark-cli` 或OpenAPI MCP后，按照载荷的业务键先查后写并回读核验；未配置时保持本地台账并标记待同步。

然后把项目 `01-原始材料` 送入OCR：

```powershell
python litigation-preservation-underwriting/scripts/ingest_case_documents.py `
  .\案件材料\起诉状.pdf .\案件材料\证据1.jpg `
  --input-root .\案件材料 `
  --output-dir .\解析结果\case-001 `
  --parameters litigation-preservation-underwriting/references/ocr-parameters.json
```

默认 `--ocr auto`：PDF和图片先送MinerU统一解析；图片自动开启OCR，PDF检测文本层后决定是否开启OCR，检测失败时保守开启。扫描件或图片型PDF可使用 `--ocr on`。

输出包括：

- `ingestion-result.json`：材料哈希、API状态、页数和总体质量；
- `ocr-quality-report.json`：逐文件质量报告；
- `combined-page-indexed.md`：按文件和页码汇总的审核文本；
- `documents/*/mineru-output/`：MinerU解析结果。

### 4. 运行结构化核保筛查

```powershell
python litigation-preservation-underwriting/scripts/review_case.py `
  litigation-preservation-underwriting/scripts/sample_case.json `
  --parameters litigation-preservation-underwriting/references/company-parameters.json `
  --causes-reference litigation-preservation-underwriting/references/general-civil-causes-of-action-2026.md
```

如果案件来自 OCR 流程，将 `ingestion-result.json` 的质量状态和材料清单写入案件 JSON 的 `document_ingestion` 字段。规则如下：

- `FAIL`：进入 `PENDING_DOCUMENTS`，停止自动审核；
- `WARN`：进入 `REFER`，先人工核验异常页和关键字段；
- `PASS`：允许进入案由与核保审核，但不免除原件核验。

### 5. 生成正式HTML和PDF报告

正式报告文件名读取 `case-meta.json.project_name`，格式为：

```text
{project_name}-诉责险审核报告-vNNN.md
{project_name}-诉责险审核报告-vNNN.html
{project_name}-诉责险审核报告-vNNN.pdf
```

例如登记项目名称为 `20000101-90001-示例申请人甲公司-1234万元` 时，PDF名称为 `20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.pdf`。申请人或金额后续变化不重命名历史报告，当前信息写入案件元数据、审核记录和报告正文。

先使用 `assets/report-template.html` 生成登记命名的正式HTML，再通过本机Microsoft Edge或Google Chrome导出PDF：

```powershell
python litigation-preservation-underwriting/scripts/export_report_pdf.py `
  ".\案件项目\20000101-90001-示例申请人甲公司-1234万元\04-审核报告\20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.html" `
  --expect-text "SZX-20000101-90001" `
  --expect-text "案件风险结论" `
  --json
```

脚本自动发现Edge或Chrome，也可通过 `--browser-path` 指定。脚本在正式落盘前检查PDF结构、页数和关键文字，并更新 `case-meta.json` 中的Markdown、HTML及PDF相对路径。PDF还须渲染检查全部页面；若导出失败，保留HTML并记录“PDF导出失败”，不得把导出失败解释为案件拒保或其他核保结论。

## 审核原则

案由只决定审查路径和重点，不单独决定拒保、承保、费率或申请保全错误。

审核必须依次经过：

1. 材料完整性与 OCR 质量；
2. 申请保全错误责任的过错、损害、因果关系和赔偿范围；
3. 保全金额、对象、方式、期间及替代方案；
4. 保险人被诉路径与损失严重度定性判断；
5. 我司业务分类、2026年度合约摘要适用与承保风险结论的独立输出。

本Skill不接收或输出被诉概率、预计律师服务费、预计赔款和期望理赔成本。

## 安全与数据边界

- MinerU 接入会把案件材料上传到第三方云端；默认业务流程视为已完成授权，明确标记涉密或禁止云处理的材料不得上传；
- Token、上传签名 URL 和结果签名 URL 不写入日志、报告或 Git；
- 原始 PDF、DOCX、MinerU OCR结果和临时目录默认通过 `.gitignore` 排除；
- HTML转PDF在本机完成，不把审核报告上传到外部转换服务；
- 关键主体、案号、诉请、金额、日期、账户、财产权属和否定性表述必须回看原件；
- `NO_AUTOMATIC_OBJECTION` 不是自动承保，`REFER` 不是自动拒保。

## 流程图

可编辑的 Excalidraw 流程图见 [诉责险审核流程.flowchart.md](诉责险审核流程.flowchart.md)，静态预览见 [诉责险审核流程.preview.svg](诉责险审核流程.preview.svg)。

## 验证

离线测试：

```powershell
python litigation-preservation-underwriting/scripts/test_ocr_intake.py
python litigation-preservation-underwriting/scripts/test_underwriting_risk_checks.py
python litigation-preservation-underwriting/scripts/test_case_project_management.py
python litigation-preservation-underwriting/scripts/test_feishu_sync.py
python litigation-preservation-underwriting/scripts/test_report_outputs.py
python litigation-preservation-underwriting/scripts/test_report_pdf_export.py
```

测试覆盖签名 URL 脱敏、ZIP 路径穿越拦截、页码重建、页数不一致、OCR质量闸门、登记报告命名、PDF原子导出及验证，以及败诉不自动拒保、超额双阈值边界、超额拒不纠正、应解除未解除和案外人异议分流。

## 许可证与使用说明

本仓库用于内部案件审核流程、规则和工具沉淀。我司业务分类和2026年度合约适用依据《诉讼财产保全责任保险核保指引》摘要输出；尚未出具的保单、保函不作为案件审核补件，实际公司权限、合约原文解释、批单和分保确认仍由业务端完成。实际承保结论仍需由核保人结合经核验案件事实和公司赔案数据确认。
