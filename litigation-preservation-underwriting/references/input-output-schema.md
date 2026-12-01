# 诉责险案件审核输入输出规范

## 1. 输入原则

- 字段值只来自原始材料、可核验查询或明确人工判断；
- 每个关键结论保留文件名、页码或段落；
- OCR失败、页数不一致或关键字段冲突必须保留失败状态；
- 输入仅限个案事实、证据及保全措施；
- 不输入律师费、赔款或综合理赔成本估算。

## 2. 最小输入

```json
{
  "case_id": "SZX-20260902-00001",
  "stage": "litigation",
  "document_ingestion": {
    "status": "PASS",
    "api_mode": "mineru_precision_v4",
    "documents": [
      {
        "document_id": "001-起诉状-a1b2c3d4",
        "source_name": "起诉状.pdf",
        "sha256": "完整SHA-256",
        "state": "done",
        "qa": {
          "status": "PASS",
          "expected_page_count": 8,
          "parsed_page_count": 8
        }
      }
    ]
  },
  "cause_of_action": {
    "raw_text": "民间借贷纠纷",
    "standard_name": "民间借贷纠纷",
    "coa_id": "COA-103",
    "source_evidence": ["起诉状第1页"]
  },
  "base_dispute": {
    "type": "private_lending",
    "claim_amount": 200000,
    "evidence_strength": "moderate",
    "standing": "clear",
    "jurisdiction": "clear",
    "limitation": "in_time",
    "adverse_facts_disclosed": true
  },
  "preservation": {
    "requested_amount": 200000,
    "necessity_evidence": "moderate",
    "objects": [
      {
        "type": "bank_account",
        "ownership": "defendant",
        "special_account": false,
        "estimated_value": 200000
      }
    ]
  },
  "wrongful_preservation_checks": {
    "amount_scope": {
      "net_supportable_amount": 200000,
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
      "third_party_objection_received": false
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
    "damage_path_reviewed": true
  },
  "decision_evidence": [
    {
      "finding_id": "BASE-001",
      "source_file": "起诉状.pdf",
      "page_or_paragraph": "第3页",
      "note": "诉讼请求和请求保全金额"
    }
  ],
  "applicant": {
    "related_party_transaction": false,
    "fraud_or_collusion_indicator": false,
    "prior_preservation_error_claims": 0,
    "repeat_litigation_pattern": false
  }
}
```

## 3. 字段说明

### document_ingestion

- `status`：`PASS`、`WARN`、`FAIL`；
- `documents[].state`：至少区分 `done`、`failed`；
- `qa`：预期页数、解析页数、字符数和异常；
- `critical_field_verifications`：关键字段回看原件的结果。

`FAIL` 时停止实质审核；`WARN` 时说明哪些字段需人工核对。

### cause_of_action

- `raw_text`：材料原文；
- `standard_name`：标准案由；
- `coa_id`：案由目录中的稳定ID；
- `source_evidence`：来源文件和页码。

原文与标准案由冲突、存在多个候选或只有旧系统字段时，标记人工复核。

### base_dispute

- `claim_amount`：诉讼或仲裁请求金额；
- `evidence_strength`：`strong`、`moderate`、`weak`、`unknown`；
- `standing`、`jurisdiction`、`limitation`；
- 已偿还、抵销、和解、撤诉、反诉及不利事实；
- 可选强化核验字段：
  - `defendant_in_bankruptcy`（布尔）：被申请人是否已被法院受理破产程序（《企业破产法》第19条）；
  - `guarantee_or_exclusion_period`（枚举：`in_time`、`possibly_expired`、`expired`）：保证期间（涉担保人）或除斥期间（涉撤销权/解除权）状态；
  - `merits_grade`（枚举：`A`、`B`、`C`、`D`）：基础案件定性评级（A清楚 / B较清楚 / C争议大 / D薄弱）；
  - `anticipated_defenses`（字符串数组）：红队推演的对方最可能提出的 2–3 项核心抗辩；
  - `prior_adverse_effective_ruling`（布尔）：基础权利是否已被生效裁判/仲裁/行政决定否定，或同类诉请已因时效/实体败诉被驳回；
  - `ip_validity_adverse`（布尔）：知识产权案件中专利权评价报告结论不利或已进入无效程序；
  - `counterclaim_offset_deducted`（布尔）：反诉或建工案件中是否已扣减本诉自身责任额/质量工期抵扣；
  - `court_security_required`（布尔）：在劳动/工伤/人损等可能依法免担保案件中，法院是否明确要求担保。

### preservation

- `requested_amount`：请求保全金额；
- `necessity_evidence`：`strong`、`moderate`、`weak`、`unknown`；
- `existing_security_covers_claim`（布尔，可选）：已有查封、抵押物或其他担保是否已覆盖债权；
- `defendant_operating_sensitivity`（字符串数组，可选）：被申请人经营敏感状态，如 `ipo_or_listed`（上市或拟上市）、`financing_or_bidding`（融资或招投标关键期）、`single_account_dependent`（依赖单一账户经营）、`real_estate_developer`（房企）；
- `estimated_duration_months`（数值，可选）：预计保全持续月数（达到 24 个月及以上提示长周期累积风险）；
- `pretrial_urgency_documented`（布尔，可选）：诉前保全紧急性事实是否已充分说明；
- `objects`：对象类型（支持 `bank_account`、`real_estate`、`presale_or_sold_real_estate`、`controlling_equity`、`listed_securities`、`perishable_goods`、`bulk_commodity`、`ship`、`intangible_asset`、`export_custom_goods` 等）、权属、估值、特殊账户、法定禁保属性；
  - 可选细化字段：`account_subtype`（支持 `migrant_worker_wage_account`、`social_security_fund_account`、`deposit_reserve_account`、`trust_property_account`、`trading_or_lc_margin_account`、`union_or_association_fund_account`、`public_welfare_facility`、`emergency_or_rescue_property`、`living_necessities` 等法〔2024〕42号第15条禁保子类）、`limit_frozen_specified`（布尔，银行账户是否明确限额冻结）、`active_sale_or_financing_pending`（布尔，不动产是否存在在途销售/交割/融资节点）；
  - `subject_grade`（枚举：`A`、`B`、`C`、`D`，可选）：保全标的分级（A 低损优先引导 / B 敏感控损 / C 高严重度专项 / D 法定禁保或原则拒保，定义见审核逻辑第 9 节）。同案多标的分级不一致时，整体结论按最高级别定性：任一标的 `D` 级 → `screening_result` 取 `HIGH_RISK` 并绑定对应一票否决编号；任一标的 `C` 级 → 至少取 `SPECIALIST_REVIEW`；
- 换封、替代担保、不可分物和行为保全特征。

### wrongful_preservation_checks

- `amount_scope.net_supportable_amount`：审慎可支持债权净额；
- `calculation_verified`：是否已核对本金、利息、费用、已还款等计算；
- `underlying_outcome`：基础案件结果和重大变化（`status` 支持新增 `right_invalidated_or_negated` 表示权利基础被生效否定）；
- `object_identity`：对象权属、案外人和实际查封对象；
- `release_mitigation`：解封触发、知悉、申请和迟延；
- `conduct_and_disclosure`：虚假、隐瞒、串通；
- `veto_screening`（对象，可选）：各否决项显式三态标注（`not_found` / `present` / `pending_verification`）。至少覆盖 11 项一票否决红线（定义见审核逻辑 5.1.1）：`product_boundary_exit`（产品边界：解封担保/执行担保/纯行为保全/证据保全）、`fraud_or_collusion`（欺诈串通）、`statutory_prohibited_property`（禁保财产）、`unrelated_third_party_property`（案外人错封）、`right_invalidated_or_repeat`（权利基础已否定/同类败诉重复保全）、`limitation_expired`（时效届满）、`disguised_conduct_preservation`（伪装行为保全）、`gross_excess_refusal_to_reduce`（严重超额拒不缩减）、`disclosure_or_compliance_refusal`（拒绝披露/留痕）、`indiscriminate_account_freeze`（无差别冻结）、`standing_fatal_defect`（主体明显不适格）；存在 `pending_verification` 时锁定不得得出"暂未发现重大风险"；任一项 `present` 且无法消除 → `screening_result` 直接取 `HIGH_RISK`，不受资料完整性影响；
- `damage_path_reviewed`：是否核查可能损害路径。

### decision_evidence

每个决定性事实至少绑定一个证据定位。只有URL、文件名而无页码时属于不完整定位。

## 4. 结构化输出

至少包括：

- `case_id`
- `screening_result`
- `decision_dimensions`
- `cause_of_action_assessment`
- `wrongful_preservation_risk_assessment`
- `material_risk_signals`
- `data_gaps`
- `referrals`
- `mitigation_actions`
- `warnings`
- `evidence_traceability`
- `wrongful_preservation_liability_path`
- `中文报告`

## 5. 风险分析维度

`decision_dimensions` 至少包括：

- `review_route`：`STANDARD_REVIEW` 或 `SPECIALIST_REVIEW_REQUIRED`；
- `evidence_status`：`COMPLETE` 或 `INCOMPLETE`；
- `legal_risk_level`：`LOW`、`MODERATE`、`HIGH` 或 `PENDING`；
- `risk_analysis_complete`：是否已补齐关键证据并完成所需专项复核。

`screening_result` 按优先级取 `OUT_OF_PRODUCT_SCOPE`（超出产品边界，退出，不进入风险分析）、`PENDING_DOCUMENTS`、`HIGH_RISK`、`SPECIALIST_REVIEW`、`MITIGATION_NEEDED` 或 `NO_MATERIAL_RISK_IDENTIFIED`。各类风险发现、补件和缓释建议仍分别保留。

## 6. 超额保全输出

`wrongful_preservation_risk_assessment.amount_scope` 至少包括：

- `requested_amount`
- `net_supportable_amount`
- `is_potential_excess`
- `potential_excess_amount`
- `excess_ratio_of_requested_amount`
- `calculation_verified`
- `status`

不设置固定比例或绝对金额决策阈值。

## 7. 中文报告

`中文报告.核心结论` 只能是：

- `超出产品边界，退出本产品路径`
- `证据不足，待补件`
- `存在重大风险`
- `需专项复核`
- `风险需缓释`
- `暂未发现重大风险`

补件清单字段：

- `缺失材料或信息`
- `补充责任方`
- `缺失影响`

重大风险字段：

- `序号`
- `风险事项`
- `事实线索`
- `风险成因`

正式报告按风险事项补充对应文件与页码，并显示实际发现的补件、专项复核事项和可验证的缓释措施。

正式报告不得出现未解释的英文状态码。报告中的外文文件名或法定主体名称可原样保留。

## 8. 文件与版本

- 结构化结果：`review-result-vNNN.json`
- Markdown：`诉责险审核报告-vNNN.md`
- HTML：`诉责险审核报告-vNNN.html`
- PDF：`诉责险审核报告-vNNN.pdf`

版本只能递增。同一版本的JSON、Markdown、HTML和PDF必须来自同一次审核结果。
