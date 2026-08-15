# 诉责险审核报告 PDF 输出设计

## 1. 目标

在现有诉责险审核 Skill 中增加正式 PDF 报告输出。每个审核版本以 HTML 为内容和版式母版，在同一案件的 `04-审核报告` 目录生成同版本 PDF，供审批、归档和传阅。正式报告文件名必须从案件登记信息生成，并与 `case-meta.json`、项目目录和案件台账的项目名称保持一致。

功能只改变报告交付格式，不改变案由判断、申请保全错误分析、超额保全双阈值、我司业务分类、合约适用或最终承保结论。

## 2. 输出约定

正式报告文件名格式：

```text
{project_name}-诉责险审核报告-{version}.{extension}
```

字段来源：

- `project_name`：直接读取 `case-meta.json`，其格式为 `YYYYMMDD-NNNNN-申请人简称-首次申请保全金额`；
- `version`：读取本次审核版本，统一使用 `v001`、`v002` 等三位版本号；
- `extension`：正式报告使用 `md`、`html` 或 `pdf`。

南通案件示例：

```text
20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.md
20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.html
20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.pdf
```

正式报告名称不得从当前目录名重新猜测，也不得由操作人再次输入申请人或金额。生成程序只读取登记文件中的 `project_name`，避免人工录入差异。申请人名称或保全金额后续变化时，历史报告不重命名；当前申请人、当前保全金额和变更情况写入报告正文、`case-meta.json` 当前字段及审核记录。

机器读取的结构化结果继续使用 `review-result-v001.json` 等内部稳定名称，避免破坏现有飞书同步和版本发现逻辑。`case-meta.json` 分别记录最新 Markdown、HTML、PDF 和结构化结果的相对路径。

PDF 必须满足以下条件：

- 使用 A4 纸张；
- 保留 HTML 报告的颜色、层级和表格结构；
- 中文可读，不出现方框、乱码或缺字；
- 结论卡片、表格行和内容块尽量避免跨页断裂；
- 页边距适合屏幕阅读和普通办公打印；
- 生成后通过文件结构、页数和关键文本检查；
- PDF 与 HTML 必须来自同一审核版本，禁止覆盖历史版本。
- 正式 Markdown、HTML 和 PDF 的文件主体必须完全一致，并与登记的 `project_name` 和审核版本一致。

## 3. 方案选择

采用本机 Chromium 系浏览器的无头打印能力，将正式 HTML 报告转换为 PDF。

选择顺序如下：

1. 命令行 `--browser-path` 指定的浏览器；
2. 环境变量 `REPORT_PDF_BROWSER` 指定的浏览器；
3. Windows 常见位置的 Microsoft Edge；
4. Windows 常见位置的 Google Chrome；
5. `PATH` 中的 `msedge`、`chrome`、`chromium` 或 `chromium-browser`。

不使用 ReportLab重新排版报告，避免维护第二套内容和样式。暂不引入 Playwright、WeasyPrint 或 wkhtmltopdf，以免增加浏览器下载、系统字体或原生库依赖。

## 4. 组件设计

### 4.1 PDF 导出脚本

新增 `litigation-preservation-underwriting/scripts/export_report_pdf.py`，负责：

- 校验输入文件是存在的本地 HTML；
- 自动向上查找或按参数读取 `case-meta.json`；
- 从 `project_name` 和审核版本生成正式输出文件名；
- 校验输入 HTML 的正式文件名是否与登记信息一致；
- 解析或指定输出目录；
- 自动发现可用浏览器；
- 在项目临时目录创建独立浏览器配置目录；
- 通过本地 `file:///` 地址无头打印；
- 检查进程返回码和 PDF 是否实际生成；
- 使用 `pypdf` 重新打开 PDF，检查页数大于零；
- 抽取文本并检查配置的关键文字；
- 以 JSON 或普通文本返回生成结果；
- 失败时返回非零退出码，并保留原 HTML。

命令接口：

```powershell
python litigation-preservation-underwriting/scripts/export_report_pdf.py `
  "案件项目/.../04-审核报告/20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.html"
```

可选参数：

```text
--case-meta PATH
--output-dir PATH
--browser-path PATH
--timeout-seconds N
--expect-text TEXT       可重复
--json
```

默认从 HTML 所在目录向上查找 `case-meta.json`，输出为 HTML 同目录、同登记主体和版本的 `.pdf`。如果目标文件已经存在，脚本拒绝覆盖；只有显式传入 `--overwrite` 才允许重建当前版本。显式输出目录只能改变存放位置，不能绕过登记命名规则修改正式文件名。

### 4.2 打印样式

更新 `assets/report-template.html` 的打印样式：

- 增加 `@page` 的 A4 尺寸和页边距；
- 使用 `print-color-adjust: exact` 保留颜色；
- 对结论卡片、提示框和表格行设置分页保护；
- 允许较长表格跨页，并让表头在新页重复；
- 避免对整个 `section` 或整个 `table` 设置不可分页，防止长章节被整体挤压或产生大块空白；
- 调整打印字号、行高和内边距，降低表格横向溢出风险；
- 对长链接、案号和连续字符启用换行。

### 4.3 Skill 工作流

更新 `SKILL.md` 和输入输出规范：

1. 先生成并核验 HTML；
2. 按 `case-meta.json.project_name` 和审核版本命名 Markdown 与 HTML；
3. 再调用 PDF 导出脚本；
4. 核验 PDF 文件、页数、关键文字、登记名称和可视化页面；
5. 在报告目录保留同名 Markdown、HTML 与 PDF；
6. 更新 `case-meta.json` 中最新 Markdown、HTML、PDF 和结构化结果的相对路径；
7. 在案件元数据或跟踪载荷中优先记录 PDF 正式报告路径，同时保留 HTML 阅读路径；
8. PDF 失败时把状态写成“PDF导出失败”，不得把案件审核本身误判为失败，也不得声称 PDF 已生成。

首个版本只要求本地生成 PDF，不在本次范围内增加飞书文件上传、在线预览地址或电子签章。

## 5. 错误处理

| 场景 | 行为 |
|---|---|
| 找不到 Edge 或 Chrome | 返回明确错误并提示使用 `--browser-path` |
| 输入不是 HTML 或文件不存在 | 生成前终止 |
| 找不到 `case-meta.json` 或缺少 `project_name` | 生成前终止，不允许手工猜测正式名称 |
| HTML 文件名与登记项目名称或版本不一致 | 生成前终止并返回期望名称 |
| 目标 PDF 已存在 | 默认拒绝覆盖 |
| 浏览器超时或异常退出 | 终止进程，返回非零状态，不删除 HTML |
| 浏览器返回成功但没有 PDF | 视为失败 |
| PDF 无页面或无法被 `pypdf` 打开 | 视为失败并删除无效临时输出 |
| 关键文字缺失 | 返回失败，提示检查HTML加载或字体问题 |
| 最终目标所在目录不可写 | 生成前终止 |

浏览器先写入同目录临时文件，验证通过后再原子替换为正式 PDF，避免留下半成品。

## 6. 安全边界

- HTML 和 PDF 转换全部在本机执行，不上传第三方平台；
- 不在命令、日志或 PDF 元数据中写入 MinerU Token、签名 URL 或其他凭据；
- 不加载远程页面，只接受本地 HTML；
- 浏览器使用一次性用户数据目录，完成后清理；
- 原始证据文件和 OCR 产物继续遵循现有 Git 忽略规则；
- PDF 是审核报告的静态副本，不替代核保人审批或电子签章。

## 7. 测试与验收

### 7.1 自动测试

新增 `test_report_pdf_export.py`，覆盖：

- 默认输出名称；
- 登记项目名称和版本的组合规则；
- 南通案件正式文件名示例；
- `case-meta.json` 缺失或字段缺失；
- HTML 文件名与登记信息不匹配；
- 显式输出目录；
- 浏览器路径优先级；
- 浏览器缺失；
- 输入文件缺失或扩展名错误；
- 默认禁止覆盖；
- 浏览器异常退出；
- 空文件或损坏 PDF 被拒绝；
- PDF 页数与关键文字检查；
- 临时目录和临时文件清理。

浏览器调用使用可控假进程或注入接口测试，避免单元测试依赖真实浏览器。另设置真实浏览器冒烟测试。

### 7.2 真实案件验收

使用以下现有文件作为迁移前的本地验收输入：

```text
案件项目/20000101-90001-示例申请人甲公司-1234万元/
04-审核报告/underwriting-review-v001.html
```

验收步骤：

1. 将现有 Markdown 和 HTML 迁移为登记名称，并同步更新 `case-meta.json` 路径；
2. 导出 `20000101-90001-示例申请人甲公司-1234万元-诉责险审核报告-v001.pdf`；
3. 用 `pypdf` 检查页数和关键文字；
4. 将全部页面渲染为 PNG；
5. 检查首页、核心发现表、第三层支撑明细和末页；
6. 确认无中文乱码、文字遮挡、表格横向裁切、异常空白页和不可读字号；
7. 确认 PDF 中案件编号、审核版本、主结论、业务分类和合约状态与 HTML 一致；
8. 确认 Markdown、HTML、PDF 和 `case-meta.json` 的报告路径均与登记项目名称一致。

## 8. 文件变更范围

计划新增：

- `litigation-preservation-underwriting/scripts/export_report_pdf.py`
- `litigation-preservation-underwriting/scripts/test_report_pdf_export.py`

计划修改：

- `litigation-preservation-underwriting/SKILL.md`
- `litigation-preservation-underwriting/agents/openai.yaml`
- `litigation-preservation-underwriting/assets/report-template.html`
- `litigation-preservation-underwriting/references/input-output-schema.md`
- `litigation-preservation-underwriting/references/case-project-management-and-feishu.md`
- `README.md`

如案件跟踪脚本当前只接受一个报告链接，再单独修改相应字段和测试。案件元数据需要新增 `latest_report_pdf` 并迁移现有正式报告路径；修改 `manage_case_project.py` 及其测试前，必须保留并审查用户尚未提交的本地改动，避免覆盖或混入无关内容。

## 9. 完成标准

功能在以下条件全部满足后视为完成：

- 新脚本可在当前 Windows 环境发现浏览器并生成有效 PDF；
- 正式报告文件名由 `case-meta.json.project_name` 和审核版本确定，并通过一致性测试；
- 单元测试和现有离线测试全部通过；
- Skill 校验通过；
- 南通案件 PDF 完成结构检查和逐页视觉检查；
- Skill 和 README 明确说明 HTML、PDF、版本、失败降级及依赖；
- Git 提交只包含本功能及明确关联的文档和测试；
- 当前分支成功推送至 GitHub。
