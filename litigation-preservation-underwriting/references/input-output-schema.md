# 结构化输入与输出

## 目录

1. 输入最小集
2. 材料接入与OCR字段
3. 案由判断字段
4. 申请保全错误重点核验字段
5. 我司业务分类与合约字段
6. 理赔成本字段边界
7. 枚举值
8. 输出解释

## 1. 输入最小集

将案件保存为 UTF-8 JSON。示例：

```json
{
  "case_id": "sample-001",
  "stage": "litigation",
  "product_scope": {
    "configured": true,
    "clause_name": "公司内部拟适用诉讼财产保全责任保险条款",
    "clause_version": "内部配置版本",
    "preservation_type": "property",
    "stage_eligible": true,
    "applicant_eligible": true,
    "territory_eligible": true,
    "proposed_limit": 12000000
  },
  "document_ingestion": {
    "status": "PASS",
    "report_path": "解析结果/case-001/ingestion-result.json",
    "documents": [
      {
        "document_id": "001-起诉状-a1b2c3d4",
        "source_name": "起诉状.pdf",
        "sha256": "示例：实际填写64位SHA-256",
        "qa": {"status": "PASS", "parsed_page_count": 8}
      }
    ]
  },
  "cause_of_action": {
    "raw_text": "买卖合同纠纷",
    "standard_name": "买卖合同纠纷",
    "coa_id": "COA-088",
    "source_evidence": [
      "起诉状首页",
      "诉讼请求及事实与理由"
    ]
  },
  "base_dispute": {
    "type": "sales_contract",
    "claim_amount": 12000000,
    "evidence_strength": "strong",
    "standing": "clear",
    "jurisdiction": "clear",
    "limitation": "in_time",
    "adverse_facts_disclosed": true
  },
  "preservation": {
    "requested_amount": 12000000,
    "necessity_evidence": "moderate",
    "estimated_duration_months": 18,
    "objects": [
      {
        "type": "bank_account",
        "ownership": "defendant",
        "special_account": false,
        "basic_operating_account": false,
        "all_accounts_requested": false,
        "statutory_prohibited": false,
        "correction_status": "not_applicable",
        "estimated_value": 12000000
      }
    ],
    "amount_exceeds_claim": false,
    "asset_indivisible": false,
    "replacement_security_offered": false,
    "replacement_unreasonably_refused": false,
    "disguised_conduct_preservation": false
  },
  "wrongful_preservation_checks": {
    "amount_scope": {
      "net_supportable_amount": 12000000,
      "calculation_verified": true,
      "correction_status": "not_needed"
    },
    "underlying_outcome": {
      "status": "no_known_adverse_change",
      "legal_and_evidence_basis_reassessed": true,
      "preservation_scope_reassessed": true
    },
    "object_identity": {
      "ownership_evidence_complete": true,
      "actual_object_matches_reviewed_object": true,
      "confirmed_unrelated_third_party_property": false,
      "third_party_correction_status": "not_applicable",
      "third_party_objection_received": false,
      "execution_objection_received": false
    },
    "release_mitigation": {
      "trigger_event": "none",
      "release_application_submitted": null
    },
    "conduct_and_disclosure": {
      "materials_authenticity_verified": true,
      "material_misrepresentation": false,
      "collusion_indicator": false,
      "adverse_facts_disclosed": true
    },
    "damage_path_reviewed": true,
    "damage_channels": []
  },
  "applicant": {
    "related_party_transaction": false,
    "fraud_or_collusion_indicator": false,
    "prior_preservation_error_claims": 0,
    "repeat_litigation_pattern": false
  },
  "company_classification_inputs": {
    "case_simple_and_evidence_sufficient": true,
    "treaty_exposure_amount": 12000000,
    "construction_scenario": "",
    "counterclaim_or_counter_arbitration": false,
    "retrial_case": false,
    "facts_unclear_or_complex": false,
    "law_uncertain": false
  },
  "decision_evidence": [
    {
      "finding_id": "BASE-001",
      "source_file": "起诉状.pdf",
      "page_or_paragraph": "第3页",
      "note": "诉讼请求及请求保全金额"
    }
  ]
}
```

案件审核输入不要求提供尚未出具的 `policy`、保函文本或实际分保确认。`product_scope` 是公司内部拟适用条款配置，不是申请人补件。`company_classification_inputs` 只用于把核保指引中的公司业务分类和2026年度合约摘要落实到当前案件，不替代合约原文、批单、公司权限审批或实际分保确认。申请人主体登记信息可通过获准的企业信息查询工具核验并记录来源、日期，不要求在案件JSON中提供 `applicant.identity_verified`。

`document_ingestion` 仅在使用原始文档接入流程时填写；人工直接录入且已经逐件核验的结构化案件可以省略，但必须在审核意见中说明材料来源。

## 2. 材料接入与OCR字段

将 `ingestion-result.json` 的必要字段写入 `document_ingestion`，或直接使用其完整对象。不得复制 Token、签名URL或本机绝对路径。

```json
{
  "document_ingestion": {
    "status": "WARN",
    "api_mode": "mineru_precision_v4",
    "documents": [
      {
        "document_id": "001-起诉状-a1b2c3d4",
        "source_name": "起诉状.pdf",
        "sha256": "64位SHA-256",
        "state": "done",
        "qa": {
          "status": "WARN",
          "expected_page_count": 8,
          "parsed_page_count": 8,
          "warnings": ["第5页文本过少"]
        }
      }
    ],
    "critical_field_verifications": [
      {
        "field": "preservation.requested_amount",
        "document_id": "001-起诉状-a1b2c3d4",
        "page": 3,
        "verification_status": "verified_against_original"
      }
    ]
  }
}
```

- `status=FAIL`：进入 `PENDING_DOCUMENTS`，禁止继续自动形成承保建议。
- `status=WARN`：`decision_dimensions.review_route` 进入专项复核，先核对异常页及关键字段；主筛查结论不使用 `REFER`。
- `status=PASS`：仅说明产物结构通过，不能替代原件核验。
- `verification_status=conflict`：进入 `PENDING_DOCUMENTS`；不得静默采用其中一个数值。
- `verification_status=ocr_only`：输出警告；对关键金额、主体、日期、财产和否定性表述应补做原件核验。

来源证据统一写成 `document_id + page + quote + verification_status`。页码使用显示页码（从1开始），不是 `content_list.json` 的零基 `page_idx`。

## 3. 案由判断字段

案由必须依据起诉状、诉讼请求、事实与理由及基础法律关系判断。法院或申请人填写的案由只是输入事实，不等于核保人已经确认。

### 3.1 输入字段

```json
{
  "cause_of_action": {
    "raw_text": "材料记载的原始案由",
    "court_recorded_name": "法院系统或受理材料记载案由，没有则省略",
    "standard_name": "核保审核建议采用的现行标准案由",
    "coa_id": "COA-088",
    "source_evidence": [
      "起诉状首页",
      "诉讼请求第1项",
      "基础合同第3条"
    ]
  }
}
```

- `raw_text`：保留业务提交材料中的原始表述，不覆盖、不改写。
- `standard_name`：按照现行案由清单确定的最低层级标准名称。
- `coa_id`：使用 [一般民事诉讼案由清单](general-civil-causes-of-action-2026.md) 的稳定流程ID；该ID是本Skill内部ID，不是法院官方编号。
- `source_evidence`：记录案由判断依据，至少指向起诉状、诉请或基础法律关系材料。
- `official_level`、`part_id`、`workflow_scope` 由脚本根据目录反查，不接受输入值直接覆盖。

### 3.2 判断状态

脚本在 `cause_of_action_assessment.status` 输出：

- `MATCHED`：案由ID或名称已与现行目录一致匹配；
- `INFERRED_FROM_LEGACY_TYPE`：仅由旧字段 `base_dispute.type` 映射，必须人工复核；
- `CONFLICT`：案由ID与输入名称冲突；
- `AMBIGUOUS`：存在多个可能案由；
- `INVALID_ID`：案由ID不存在；
- `UNMATCHED`：输入名称无法匹配；
- `MISSING`：缺少案由输入。

案由缺失、无匹配或ID无效进入补件；案由冲突或模糊匹配进入专项复核。案由本身不得作为单独拒保理由。

### 3.3 输出对象

```json
{
  "cause_of_action_assessment": {
    "status": "MATCHED",
    "raw_text": "买卖合同纠纷",
    "submitted_standard_name": "买卖合同纠纷",
    "coa_id": "COA-088",
    "standard_name": "买卖合同纠纷",
    "official_level": 3,
    "part_id": "P04",
    "workflow_scope": "general_contentious",
    "second_level_category": "十、合同纠纷",
    "confidence": "high",
    "match_basis": "validated_coa_id",
    "source_evidence": [
      "起诉状首页",
      "诉讼请求及事实与理由"
    ],
    "alternatives": [],
    "underwriting_effect": {
      "risk_route": "standard_review",
      "review_focus": [
        "按一般争讼案件标准流程审核"
      ],
      "decision_effect": "案由仅决定审查路径和重点，不单独决定承保、拒保或费率"
    }
  }
}
```

`risk_route` 可能为：

- `standard_review`
- `enhanced_review`
- `specialist_review`
- `noncontentious_route`
- `special_litigation_route`
- `unclassified`

## 4. 申请保全错误重点核验字段

`wrongful_preservation_checks` 是核心输入，不是可选备注。缺失时脚本进入 `PENDING_DOCUMENTS`。

### 4.1 金额与范围 `amount_scope`

- `net_supportable_amount`：逐项扣除已付款、和解调减、抵销/反诉、质量扣款和明显缺乏依据金额后的审慎可支持债权净额；
- `calculation_verified`：是否已对照合同、流水、对账和反证逐项核验；
- `correction_status`：`not_needed`、`reduced_before_binding`、`replacement_or_limit_freeze`、`pending`、`refused`。

脚本计算：

- `potential_excess_amount = max(requested_amount - net_supportable_amount, 0)`；
- `excess_ratio_of_requested_amount = potential_excess_amount / requested_amount`；
- `is_potential_excess` 只表示计算结果是否大于零；
- 不输出统一监控阈值、阈值突破项或阈值内外状态；
- 疑似超额只作事实提示，不自动触发条件承保、拒保、业务分类变化或合约状态变化。

比例分母固定使用请求保全金额。是否需要缩减、限额冻结、换封或拒保，由人工结合债权依据、争议结构、标的可分性和申请时合理性判断。

### 4.2 基础诉讼变化 `underlying_outcome`

- `status`：见第6节枚举；
- `legal_and_evidence_basis_reassessed`：结果或证据变化后是否重新审查申请时的合理依据；
- `preservation_scope_reassessed`：是否同步复核调减、换封或解除。

败诉、撤诉、少额支持或关键证据不利只触发复核，不自动输出“申请保全错误”。

### 4.3 对象及第三人 `object_identity`

必须记录权属证据是否完整、实际执行对象是否与案件审核对象一致、是否存在已确认无关案外人财产、依法不得保全财产、案外人异议或执行行为异议。使用 `third_party_correction_status` 和 `objects[].correction_status` 区分 `pending_review`、`removed_or_replaced`、`refused`、`implemented_uncorrected`、`not_applicable`。法院已实施查封不等于保险人可以跳过权属核验。

### 4.4 解除与减损 `release_mitigation`

`trigger_event` 为 `none` 或第6节列明的法定解除触发事项。触发后必须补充：

- `trigger_date`；
- `known_date`；
- `release_application_submitted`；
- `application_date`（已申请时）；
- `timeliness_assessment`：`not_due`、`timely_submitted`、`delay_with_justification`、`unjustified_delay` 或 `refused`；
- 可选的 `court_order_date`、`actual_release_date`。

已触发法定解除事项但尚未申请解除时，不只凭布尔值直接拒保。只有 `timeliness_assessment` 已确认属于 `unjustified_delay` 或 `refused` 时，脚本才列入一票否决/立即减损事项。

### 4.5 欺诈披露与损失路径

`conduct_and_disclosure` 记录真实性、重大虚假陈述、串通和不利事实披露。`damage_path_reviewed` 必须为 `true`；`damage_channels` 仅定性记录资金利差、经营中断、价差、仓储物流、第三人损失及错误保全损害诉讼费用等损失路径，不填写预计金额。

## 5. 我司业务分类与合约字段

`company_classification_inputs` 用于补充仅凭案由、金额、程序和保全标的无法确定的公司分类事实：

- `case_simple_and_evidence_sufficient`：是否已经确认案情简单且证据充分；原指引鼓励类案由只有在该字段为 `true` 时才可标记为鼓励类；
- `treaty_exposure_amount`：拟定最大保险责任金额；缺失时脚本可暂以请求保全金额展示代理值，但合约/容量状态保持待核实；
- `construction_scenario`：`owner_sues_contractor_quality_or_accident` 或 `owner_sues_actual_contractor_overpayment_or_delay`；
- `counterclaim_or_counter_arbitration`、`retrial_case`：是否属于反诉/反仲裁或再审；
- `facts_unclear_or_complex`、`law_uncertain`：是否命中原指引严格限制类事实；
- `defendant_standing_defective`、`strictly_restricted_guarantee_type`：是否存在被告主体明显不适格，或反担保、执行担保、行为担保、证据保全、解除保全业务；
- `defendant_intentional_or_gross_negligence_loss`、`unapproved_settlement_or_negotiation`、`counter_guarantee_dispute`：合约除外核验字段。

保全标的可补充 `pre_sold_or_presold_real_estate`、`third_party_sold_real_estate`、`seasonal_goods`、`securities_settlement_fund`、`restricted_asset_under_company_policy` 或 `treaty_excluded_asset`。

输出 `company_business_and_treaty_assessment`，至少包括：

- `company_business_category`、`classification_reasons`、`all_matched_categories`、`classification_conflicts`；
- `classification_notes`：鼓励类前提缺失、疑似超额纯提示等不改变主分类的说明；
- `treaty_scope_status`、`treaty_scope_reasons`；
- `capacity_status`、`capacity_status_reasons`；
- `treaty_status`、`treaty_reasons`；
- `capacity_application`：金额口径、8000万元单一危险单位、50%自留、50%分出且最高4000万元，以及建设工程3500万元限制；
- `outside_treaty_cap`：合约除外业务500万元提示限额；
- `claims_conditions` 和证据边界声明。

业务分类、合约范围、容量状态和案件风险结论必须分开显示。同一案件命中多类时采用最严格分类为主分类并披露全部命中项；“一般类”是未命中指引明列分类时的内部兜底标签，不得伪装成原指引原文。疑似超额计算结果不自动改变业务分类或合约状态。明确的合约除外优先显示，不得被其他资料缺口遮盖；容量判断缺少拟承保最大责任金额时单独输出 `PENDING_INFORMATION`。

## 6. 理赔成本字段边界

输入不得包含 `cost_model`、被诉概率、责任成立概率、预计律师服务费、预计赔款或期望理赔成本字段。输出也不生成这些字段。案件报告只识别被诉路径和可能损失类型，不做概率或金额预测。

## 7. 枚举值

- `stage`: `pre_litigation`、`litigation`、`arbitration`
- `evidence_strength`: `strong`、`moderate`、`weak`
- `standing` / `jurisdiction`: `clear`、`disputed`、`defective`
- `limitation`: `in_time`、`interrupted_or_suspended`、`possibly_expired`、`expired`
- `necessity_evidence`: `strong`、`moderate`、`weak`、`none`
- `ownership`: `defendant`、`co_owned`、`third_party`、`uncertain`
- `underlying_outcome.status`: `no_known_adverse_change`、`pending`、`partially_rejected`、`materially_reduced`、`fully_rejected`、`withdrawn`、`not_accepted`、`settled_or_paid`、`key_evidence_adverse`
- `company_business_category`: `鼓励类`、`一般类`、`谨慎类`、`限制类`、`严格限制类`
- `treaty_scope_status`: `APPLICABLE`、`EXCLUDED`、`PENDING_INFORMATION`
- `capacity_status`: `WITHIN_CAPACITY`、`OUTSIDE_CAPACITY`、`PENDING_INFORMATION`
- `treaty_status`: `APPLICABLE`、`EXCLUDED`、`OUTSIDE_CAPACITY`、`PENDING_INFORMATION`
- `release_mitigation.trigger_event`: `none`、`pretrial_not_filed_within_30_days`、`arbitration_not_accepted_or_withdrawn`、`arbitration_claim_rejected`、`court_not_accepted_or_withdrawn`、`effective_judgment_rejected_claim`、`other_legal_release_event`
- 常见 `objects[].type`：
  - `bank_account`
  - `cash`
  - `real_estate`
  - `nonlisted_equity`
  - `listed_securities`
  - `inventory`
  - `perishable_goods`
  - `bulk_commodity`
  - `ship`
  - `intangible_asset`
  - `receivable_or_claim`
  - `export_custom_goods`

## 8. 输出解释

脚本输出：

- `中文报告`: 面向核保人员的唯一正式报告数据源，包含核心结论、结论说明、处理要求、案件概要、与结论对应的处理清单、重要提示、主要依据和报告限制
- `screening_result`: `PENDING_DOCUMENTS`、`DECLINE`、`CONDITIONAL` 或 `NO_AUTOMATIC_OBJECTION`
- `decision_dimensions`: 主筛查结论、专项复核路径、证据完整性、法律风险等级和最终建议是否具备形成条件
- `document_ingestion_assessment`: OCR状态、逐件状态、关键字段核验冲突和自动审核放行边界
- `cause_of_action_assessment`: 标准案由、目录层级、匹配状态、置信度、流程范围及其对核保路径的影响
- `product_scope_assessment`: 公司内部拟适用产品范围，不要求已签发保单或保函
- `wrongful_preservation_risk_assessment`: 四类重点场景、疑似超额金额及比例、解除触发事项、损失路径和保后监控动作
- `company_business_and_treaty_assessment`: 我司业务分类、分类理由、全部命中项、分类冲突、合约范围状态、容量状态、容量测算及合约摘要边界
- `merits_assessment`、`preservation_assessment`、`applicant_assessment`: 基础诉讼、保全和申请人三个独立审核模块
- `defence_and_indemnity_path`: 仅记录抗辩费用触发与赔偿责任成立要素，不预测律师服务费或赔款
- `evidence_traceability`: 结论与来源文件、页码或段落的证据锚点
- `hard_stops`: 一票否决或无法在当前条件下承保的事实
- `referrals`: 专项法律、程序或保全标的复核事项，是中间处理状态，不表示总公司权限审核或最终承保结论
- `conditions`: 可在出单前完成的风险缓释条件
- `data_gaps`: 缺少材料或必要结构化核验字段

`NO_AUTOMATIC_OBJECTION` 不是自动承保，只表示结构化规则未发现硬性问题，仍需核保人完成案件事实、法律和风险复核。

除 `中文报告` 外的字段属于机器接口，可为保持自动化兼容性使用稳定英文枚举。正式 Markdown、HTML 和 PDF 不得直接展示这些字段名或英文枚举。

## 9. 报告呈现

审核报告使用五段紧凑结构：核心结论、案件概要、结论对应处理事项、关键核保判断、主要依据。核心结论只能是“补件后审”“拒保”“条件承保”或“建议承保”，必须先于分析正文出现，并附一句决定性理由。

结论对应处理事项只显示与主结论相符的一个模块：

- 补件后审：每项包含“缺失材料或信息、补充责任方、缺失影响”；
- 拒保：每项包含“拒保理由、事实依据、规则依据”；
- 条件承保：每项为出单前可验证、可关闭的条件；
- 建议承保：只显示重要监控提示。

无关模块直接省略，不使用“本节无异常”占位。关键核保判断最多五项，主要依据最多八项。HTML版本使用 `assets/report-template.html`，正式报告只读取 `中文报告`；所有占位符都必须替换完成。

正式报告内容严格使用中文。原始文件名、案号、法规或标准编号以及必要专有名称可以保留原文；英文标题、机器状态码、英文字段名、下划线键名和未替换占位符不得进入正式报告。

### 9.1 正式报告命名

正式报告文件名从 `case-meta.json.project_name` 和审核版本生成：

```text
{project_name}-诉责险审核报告-vNNN.md
{project_name}-诉责险审核报告-vNNN.html
{project_name}-诉责险审核报告-vNNN.pdf
```

`project_name` 保留首次登记口径，格式为 `YYYYMMDD-NNNNN-申请人简称-首次申请保全金额`。申请人或金额后续变化不重命名历史报告，当前信息和变更情况写入报告正文及审核记录。机器读取的结构化结果继续使用 `review-result-vNNN.json`。

### 9.2 报告路径字段

当前审核版本完成后，`case-meta.json` 使用下列相对路径字段：

```json
{
  "latest_review_result": "04-审核报告/review-result-v001.json",
  "latest_report_markdown": "04-审核报告/20000101-90001-申请人简称-1234万元-诉责险审核报告-v001.md",
  "latest_report_html": "04-审核报告/20000101-90001-申请人简称-1234万元-诉责险审核报告-v001.html",
  "latest_report_pdf": "04-审核报告/20000101-90001-申请人简称-1234万元-诉责险审核报告-v001.pdf"
}
```

路径必须与真实文件、登记项目名称和版本一致。不得把不存在的 PDF 路径写入元数据。

### 9.3 PDF导出状态

PDF由正式HTML通过 `scripts/export_report_pdf.py` 在本地转换。成功条件包括文件存在、页数大于零、关键文字可提取以及逐页视觉检查通过。失败时保留Markdown和HTML，并明确记录“PDF导出失败”及原因；PDF生成状态不改变 `screening_result` 或最终案件风险结论。
