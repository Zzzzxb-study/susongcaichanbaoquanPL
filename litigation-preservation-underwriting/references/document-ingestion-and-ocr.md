# 材料接入与 MinerU OCR 规范

## 1. 定位

MinerU 只负责把 PDF、图片和 Office 文档转换为可检索文本、表格及页码锚点。它不负责判断案由、证据真伪、诉讼胜败、申请保全错误或个案风险结论。

生产路径使用 MinerU Precision API v4，避免把 MCP、网页自动化或 Flash 接口作为正式审核链路。对PDF和图片采取效率优先策略：环境已配置Token且无禁止外部处理的明确限制时，接收后先调用MinerU，不先逐页人工转写或尝试多套本地OCR。默认采用 `pipeline`、中文、开启表格、关闭公式。官方接口说明见 <https://mineru.net/apiManage/docs>，产物说明见 <https://opendatalab.github.io/MinerU/reference/output_files/>。

## 2. 强制流程

```mermaid
flowchart TD
    A["接收原始材料"] --> B["范围、格式、大小与哈希校验"]
    B -->|不合格| X["拒绝处理或补件"]
    B --> C{"已有相同哈希与配置的可用结果"}
    C -->|是| G
    C -->|否| D["同批申请短时效上传地址"]
    D --> E0["最多4个文件并发直传 MinerU"]
    E0 --> E["异步轮询解析结果"]
    E -->|失败/超时| Y["保留错误摘要并人工处理"]
    E --> F["下载并安全解压结果 ZIP"]
    F --> G["生成全文、逐页文本与质量报告"]
    G --> H{"OCR质量闸门"}
    H -->|FAIL| X
    H -->|WARN| I["人工核对关键字段后进入审核"]
    H -->|PASS| J["进入案由判断与案件风险分析"]
```

不得跳过 OCR 质量闸门。`PASS` 只说明解析产物结构可用，不代表内容准确；金额、主体、日期、案号、账户、财产权属、诉请、保全金额和否定性表述始终需要回看原件。

## 3. 调用方式

环境变量优先读取 `MINERU_API_TOKEN`，兼容 `MINERU_TOKEN`。不得把 Token 写入 JSON、命令行、日志、审核报告或压缩包。

先检查配置，输出只包含是否存在，不显示 Token：

```powershell
python scripts/ingest_case_documents.py --check-config --parameters references/ocr-parameters.json
```

处理案件材料：

```powershell
python scripts/ingest_case_documents.py .\案件材料\起诉状.pdf .\案件材料\证据1.jpg `
  --input-root .\案件材料 `
  --output-dir .\解析结果\case-001 `
  --parameters references/ocr-parameters.json
```

可用 `--ocr auto|on|off` 控制 OCR：图片在 `auto` 下开启；PDF由接入脚本抽样检测文本层并决定是否开启OCR，但无论是否存在文本层，PDF仍优先通过MinerU统一解析全文、表格和页码锚点；Office文档默认关闭OCR。

## 4. 输入安全控制

- 输入路径解析后必须位于 `--input-root` 内，禁止越界读取。
- 仅接受参数文件白名单中的扩展名；单文件默认不超过 200 MB。
- 每个文件计算 SHA-256，并使用不含绝对路径的内部文档 ID。
- 同批相同 SHA-256 和 OCR 模式的文件只提交一次；重复文件名记录在结果中。
- 输出目录已有相同哈希、OCR模式和解析配置的 PASS/WARN 结果时直接复用，FAIL 结果不得复用。
- 同一 MinerU 批次的上传默认并发数为 4，可配置为 1 至 8。
- 一批签名地址最多申请 50 个，超过时自动分批。
- 上传地址和结果地址必须是 HTTPS，主机名必须符合参数文件允许后缀。
- 错误日志必须删除 URL 查询参数，防止签名泄露。
- 下载 ZIP 必须限制体积并防止绝对路径、`..` 路径穿越和符号链接。
- 原始案件材料会上传至 MinerU 云端。本项目默认业务流程视为已完成公司侧第三方处理授权；如案件被明确标记为涉密、禁止云处理或用户另有指示，应停止上传并改用公司批准的本地OCR流程。

## 5. 产物

每个案件输出：

- `ingestion-result.json`：材料清单、哈希、API 状态、解析文件相对路径和总体质量状态；
- `ocr-quality-report.json`：逐文件质量检查、警告和失败原因；
- `combined-page-indexed.md`：按文件、按页汇总的审核输入文本；
- `documents/<document_id>/page-indexed.md`：由 `content_list.json` 重建的逐页文本；
- `documents/<document_id>/mineru-output/`：MinerU 原始解析结果。

产物不得保存 Token、上传签名 URL、结果签名 URL或本机绝对路径。

## 6. OCR 质量闸门

### FAIL

出现任一项即停止自动审核并补件/人工处理：

- API 任务失败、超时或 ZIP 下载失败；
- ZIP 非法或解压越界；
- 缺少 `full.md` 或 `content_list.json`；
- `content_list.json` 无法解析；
- 可核对时，解析页数与原 PDF 页数不一致；
- 没有任何可用文本或页码锚点。

### WARN

允许进入人工复核，不得把 OCR 字段直接认定为事实：

- PDF 页数无法独立核对；
- 空白/极短页占比超过阈值；
- PDF 文本层检测失败后自动启用 OCR；
- 表格、手写体、印章覆盖、低分辨率、旋转页或复杂多栏导致识别风险；
- 只有全文 Markdown，没有能够定位到页码的证据块。

### PASS

结构完整、存在页码锚点、页数校验未发现差异且没有达到警告阈值。PASS 后仍需对关键字段执行原件核验。

## 7. 案件风险分析的证据规则

案由和每项关键事实都应记录：

```json
{
  "document_id": "001-complaint-a1b2c3d4",
  "source_name": "起诉状.pdf",
  "page": 3,
  "quote": "申请冻结被申请人银行存款人民币……",
  "verification_status": "verified_against_original"
}
```

`verification_status` 只能使用：

- `ocr_only`：仅来自 OCR，不能作为已证实事实；
- `verified_against_original`：已回看原件；
- `conflict`：OCR、材料之间或原件与录入不一致；
- `not_found`：未在材料中找到。

OCR 冲突不得由模型静默选择。金额、主体、财产标识或诉请存在冲突时，至少进入补件或专项复核。

## 8. 回退路径

1. API 失败：保留原件哈希和脱敏错误摘要，重新提交或人工整理；不得反复无上限重试。
2. 单页质量差：要求清晰扫描件，或仅对问题页重新 OCR。
3. 表格错位：以原件逐格核对，禁止从错位表格自动计算保全金额。
4. Office 解析异常：由提交方导出带页码的 PDF 后重试。
5. 涉密材料不允许云处理：转公司批准的本地 OCR，并保持相同输出字段和质量闸门。
