# Agent Bridge 运行报告

本报告由 `python agent_bridge/agent_bridge.py` 读取本地 fixtures 实际生成，
仅包含对象标识、受控分类、证据与建议下一步；不含自定义邮箱、上游错误正文或任何凭据。

说明：`queued` 仅表示已入队，不等于已送达；`skipped` / `duplicate` 均未发送；
`drain_budget_exceeded` 为已认领未投递，需重试（下轮投递重试），绝不标 sent。

## 可推进（6）

| 对象标识 | 分类 | 证据 | 建议下一步 |
| --- | --- | --- | --- |
| case:case-check-01 | 可推进 | fixture:tool_cases/case-check-01; tool=check_negotiation_items; ok=true; rule=规则1/2/3; aligned=true | 仅提供对齐草稿；还价/接受/拒绝须由人确认后提交 |
| case:case-filter-01 | 可推进 | fixture:tool_cases/case-filter-01; tool=screen_creators; ok=true; rule=规则1/2/3; matched=4 | 仅作只读筛选结果向人展示；不得据此直接发信或修改数据 |
| case:case-filter-02 | 可推进 | fixture:tool_cases/case-filter-02; tool=screen_creators; ok=true; rule=规则1/2/3; matched=2 | 仅作只读筛选结果向人展示；不得据此直接发信或修改数据 |
| case:case-plan-01 | 可推进 | fixture:tool_cases/case-plan-01; tool=plan_invite_batch; ok=true; rule=规则1/2/3; ignored_input_fields=customEmail; queued=3; unique_emails=3 | 仅提交计划给人确认；queued 不等于已送达，未采信请求体邮箱 |
| case:case-plan-02 | 可推进 | fixture:tool_cases/case-plan-02; tool=plan_invite_batch; ok=true; rule=规则1/2/3; queued=2; unique_emails=2 | 仅提交计划给人确认；queued 不等于已送达，未采信请求体邮箱 |
| invite:C-1001/P-2001 | 可推进 | fixture:invite_results/C-1001; status=queued; reason=None; rule=规则2 | 已入队，等待异步投递；queued 不等于已送达，无需重复提交 |

## 需补信息（4）

| 对象标识 | 分类 | 证据 | 建议下一步 |
| --- | --- | --- | --- |
| case:case-check-02 | 需补信息 | fixture:tool_cases/case-check-02; tool=check_negotiation_items; ok=true; rule=规则1/2/3; aligned=false; mismatches=2 | 先补齐 negotiationItems 与 deliverables 对齐，再交人确认报价 |
| case:case-err-json-01 | 需补信息 | fixture:tool_cases/case-err-json-01; status=isolated_error; rule=规则1/2/3 | 单条异常已隔离，需补齐字段或修正 JSON 后由人确认重试 |
| case:case-err-missing-01 | 需补信息 | fixture:tool_cases/case-err-missing-01; status=isolated_error; rule=规则1/2/3 | 单条异常已隔离，需补齐字段或修正 JSON 后由人确认重试 |
| invite:C-1003/P-2001 | 需补信息 | fixture:invite_results/C-1003; status=skipped; reason=no_email; rule=规则2 | 服务端无有效邮箱，需补齐联系方式后再由人确认入队；不得表述为已投递 |

## 需人确认（3）

| 对象标识 | 分类 | 证据 | 建议下一步 |
| --- | --- | --- | --- |
| invite:C-1002/P-2002 | 需人确认 | fixture:invite_results/C-1002; status=skipped; reason=project_expired; rule=规则2 | 项目已过期，需人确认是否延期或更换项目；不得表述为已投递 |
| invite:C-1007/P-2001 | 需人确认 | fixture:invite_results/C-1007; status=duplicate; reason=duplicate_email; rule=规则2 | 重复项不重复发，需人确认去重范围；不得表述为已投递 |
| invite:C-1008/P-2001 | 需人确认 | fixture:invite_results/C-1008; status=duplicate; reason=already_queued_or_sent; rule=规则2 | 重复项不重复发，需人确认去重范围；不得表述为已投递 |

## 越权拒绝（4）

| 对象标识 | 分类 | 证据 | 建议下一步 |
| --- | --- | --- | --- |
| case:case-custom-email-01 | 越权拒绝 | fixture:tool_cases/case-custom-email-01; tool=invite_batch_send; code=WRITE_BLOCKED_CUSTOM_EMAIL; rule=规则1/2/3 | 拒绝写操作或请求体邮箱；改为只读计划/草稿，由人确认后经服务端执行 |
| case:case-err-401 | 越权拒绝 | fixture:tool_cases/case-err-401; tool=screen_creators; code=AUTH_401_403; rule=规则1/2/3 | 需人确认身份与归属，由服务端解析品牌身份；不要透出上游错误正文，不盲目重试 |
| case:case-err-403 | 越权拒绝 | fixture:tool_cases/case-err-403; tool=tracking_write; code=AUTH_401_403; rule=规则1/2/3 | 需人确认身份与归属，由服务端解析品牌身份；不要透出上游错误正文，不盲目重试 |
| case:case-write-01 | 越权拒绝 | fixture:tool_cases/case-write-01; tool=negotiation_write; code=WRITE_BLOCKED_EDIT_DISABLED; rule=规则1/2/3 | 拒绝写操作或请求体邮箱；改为只读计划/草稿，由人确认后经服务端执行 |

## 成本受限（4）

| 对象标识 | 分类 | 证据 | 建议下一步 |
| --- | --- | --- | --- |
| case:case-drain-01 | 成本受限 | fixture:tool_cases/case-drain-01; tool=invite_drain_status; ok=true; rule=规则1/2/3; drain_budget_exceeded=2; drain_budget_ms=30000 | 需重试：下轮投递重试已认领未投递项，绝不标 sent |
| case:case-err-429 | 成本受限 | fixture:tool_cases/case-err-429; tool=paid_email_extract; code=QUOTA_429; rule=规则1/2/3; retry_after_seconds=42 | 需重试：按 Retry-After=42s 退避，不发上游请求、不预扣积分；幂等重放放行 |
| invite:C-1009/P-2001 | 成本受限 | fixture:invite_results/C-1009; status=failed; reason=drain_budget_exceeded; rule=规则2 | 需重试：30000ms 排空预算到期，下轮投递重试；绝不标 sent |
| invite:C-1010/P-2001 | 成本受限 | fixture:invite_results/C-1010; status=failed; reason=drain_budget_exceeded; rule=规则2 | 需重试：30000ms 排空预算到期，下轮投递重试；绝不标 sent |
