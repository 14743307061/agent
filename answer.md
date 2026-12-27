# 技术实习生（AI Agent 研发工具方向）笔试答卷

> 姓名：`<姓名>`（提交邮件主题按实际姓名填写）  
> 提交物：本文件（第 1、2、4 题与加分题）+ `agent_bridge/`（第 3 题代码、fixtures、测试、README、报告、错误日志）+ 根目录 `report.md`、`errors.log`（与 `agent_bridge/` 下一致）  
> 说明：本卷自包含；`report.md` / `errors.log` 由本地实跑生成，未改写运行输出。

---

## 第 1 题：需求拆解与权限边界（25 分）

### 1.1 需向产品业务方澄清的问题（≤6 个）

| # | 澄清问题 | 影响哪一步实现 |
| --- | --- | --- |
| 1 | 「服务端解析收件邮箱」的权威字段是什么？`hasContact=true` 但邮箱为空/退信时如何标记，后续是否允许重新提取？ | 规则 1 排除条件、规则 2 `plan_invite_batch` 的 `skipped/no_email` 判定与重试入口 |
| 2 | 配额「同一用户未完成上限 3、窗口内 30 次/60 秒」的计数键与幂等键由谁生成、如何定义「未完成」？ | 配额预检、429 + `Retry-After` 返回、幂等重放放行、不预扣积分 |
| 3 | 项目「过期」按服务端时区还是本地时间判定？「先落库再入队」是否需要事务保证原子性？ | 规则 2 `skipped/project_expired` 判定、落库与入队顺序、并发下重复发送防护 |
| 4 | 异步投递「每 15 秒认领 5 条、排空预算 30000ms」由平台后台 worker 还是 Agent 侧触发？下轮重试的退避由谁调度？ | `drain_budget_exceeded` 的标记、重试触发方、绝不标 `sent` 的语义落地 |
| 5 | 议价写操作的 `threadVersion` / `idempotencyKey` / `eventId` 由谁生成？「编辑开关」的配置粒度（品牌/项目/线程）与 `current >= incoming` 比较口径是什么？ | 规则 3 归属校验、事件去重、旧事件 `applied=false`、审计记录与编辑开关拒绝 |
| 6 | 品牌方用户的 OAuth 身份如何映射到品牌归属？积分余额在前端/Agent 侧只读展示的口径是什么？ | 401/403 映射、规则 1 积分余额服务端为准、跨品牌数据隔离与凭据归属 |

### 1.2 单人单周期任务表（覆盖契约、权限、Agent 接入、验证四层）

| 层 | 任务 | 产出物 | 验收条件 | 依赖 | 风险 |
| --- | --- | --- | --- | --- | --- |
| 契约 | 定义 3 个受控工具与 Agent 输出 JSON Schema | `schemas/*.json`、字段字典 | `additionalProperties:false`；禁止参数无法进入；枚举 category 完整 | Q1、Q5 澄清 | 字段口径变更导致返工 |
| 契约 | 梳理逐行状态与错误码映射表 | 状态/错误映射表 | 429/401/403/`drain_budget_exceeded` 映射唯一；不透出上游正文 | 契约 Schema | 上游错误文案含敏感信息 |
| 权限 | 明确三类清单与服务端归属校验点 | 权限矩阵 | 请求体邮箱、积分余额、凭据、写操作均落到服务端 | Q2、Q6 澄清 | Agent 侧误持有写权限 |
| 权限 | 定义配额预检与幂等重放 | 预检规则与配额日志 | 超限不发上游、不预扣积分；幂等重放放行 | Q2 澄清 | 并发计数竞态 |
| Agent 接入 | 实现 `agent_bridge` 只读/计划/草稿桥接 | `agent_bridge.py`、`fixtures.json` | 三个纯函数 + 可 mock `call_tool` + HTTPS 替换位；无硬编码密钥 | 契约、权限 | mock 与真实响应结构漂移 |
| Agent 接入 | 编写系统 Prompt 与升级规则 | Prompt 模板、自查清单 | 三条可执行规则；无证据不输出结论 | 契约 | 模型臆测「已送达」 |
| Agent 接入 | 接入 Claude Code skill/MCP 与 n8n 骨架 | 结构配置骨架 | 只含结构字段、无凭据；写操作节点必经人工审批 | Schema | 审批节点被跳过 |
| 验证 | 编写单测与 fixtures 全路径覆盖 | `test_agent_bridge.py` | ≥6 个单测全过；四类异常隔离、单条失败不中断 | 桥接实现 | 边界样本遗漏 |
| 验证 | 报告一致性与安全自查 | `report.md`、`errors.log` | 同输入连跑两次完全一致；无「已发送」误报、无上游正文/邮箱泄露 | 单测 | 输出含时间戳导致不可复现 |

### 1.3 三类权限清单（逐条依据规则）

**可读可建议**
- 达人只读筛选（`hasContact=true`、默认 TikTok/Global/all/pro）→ 规则 1。
- 项目、报价线程、合作订单状态、交付追踪只读查询 → 规则 3、规则 4（读接口不写库）。
- 邀请批次计划（逐行 `queued/skipped/duplicate/failed`）→ 规则 2（只出计划，不发送）。
- `negotiationItems` 与 `deliverables` 对齐校验与议价草稿 → 规则 3。
- 配额/积分余额只读展示 → 规则 1（余额以服务端为准）。

**需人确认**
- 批量发送邀请（先落库再入队、200 去重邮箱上限、逐行确认）→ 规则 2。
- 报价确认并生成合作订单 → 规则 3（确认后才有订单）。
- 还价/接受/拒绝写操作（服务端解析身份、校验归属、带 `threadVersion` 与 `idempotencyKey`，编辑开关开启）→ 规则 3。
- 交付追踪写操作：登记视频、改成本/标签、隐藏条目、刷新、加标签 → 规则 4（需校验归属人）。
- 付费搜索/邮箱提取（触发配额与积分消耗）→ 规则 1。

**绝对禁碰**
- 采信请求体邮箱 / 自定义收件邮箱 → 规则 2（收件邮箱由服务端解析，请求体邮箱一律不采信）。
- 客户端覆写积分余额 → 规则 1（余额以服务端为准）。
- 持有数据库凭据、支付权限、服务端密钥或会话凭据；自行发钱、自行改服务端口径 → 业务背景原则与规则 1/3。
- 绕过编辑开关的议价直写、伪造 `threadVersion`/`idempotencyKey`/`eventId` → 规则 3。
- 把 `queued` 表述为「已送达」、把 `skipped`/`duplicate` 写成「已发送」、把 `drain_budget_exceeded` 标 `sent` → 规则 2。
- 向 Agent 或日志透出上游错误正文 → 第 2 题输出契约（只透出受控错误码与 `Retry-After` 秒数）。

**重点归属逐项说明**

| 对象 | 归属与依据 |
| --- | --- |
| 请求体邮箱 | 一律不采信；只采信服务端解析结果（规则 2）。Agent 不接收、不输出自定义邮箱字段。 |
| 批量发送 | 人确认后由服务端先落库再入队，异步 worker 按 15 秒/5 条、30000ms 预算投递（规则 2）；Agent 只出计划。 |
| 议价写操作 | 服务端解析品牌身份、校验归属、生成/校验 `threadVersion` 与 `idempotencyKey`，按 `eventId` 去重并留审计；编辑开关关闭即拒绝（规则 3）。Agent 只出草稿。 |
| 报价确认 | 人确认后由服务端生成合作订单；此后 Agent 仅只读查状态（规则 3）。 |
| 追踪写操作 | 服务端校验归属人后执行（规则 4）；Agent 不写库。 |
| 积分余额 | 服务端为准，客户端不能覆写（规则 1）；Agent 只读展示并给出成本受限提示。 |
| 凭据 | 服务端安全域持有；Agent 侧不保存会话凭据、服务端密钥、数据库凭据与支付权限（业务背景 + 规则 1/3）。 |
| 品牌身份归属 | 服务端解析，不由 Agent 从用户自然语言推断（规则 3/4）。 |

### 1.4 工程师同步消息（≤150 字）

> 背景：达人合作平台要开放给品牌方 Agent，发信、议价与改动须人确认。已完成：权限边界清单、3 个受控工具 Schema 与本地 agent_bridge 校验流程（13 单测通过）。需你确认：服务端邮箱解析字段、配额幂等键与编辑开关默认值、共享权限。请周五 18:00 前回复，逾期按默认实现。

---

## 第 2 题：工具契约与结构化输出（25 分）

### 2.1 三个受控工具输入 JSON Schema

共同约定：`additionalProperties: false` 强制拒绝白名单外参数；`x-data-source` 为数据来源，`x-forbidden-params` 列出典型被拦截字段（仅记录字段名，绝不回显字段值）。

#### ① `screen_creators`（只读筛选）

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "screen_creators",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "platform": {"type": "string", "default": "TikTok", "enum": ["TikTok", "Instagram", "YouTube", "all"]},
    "region": {"type": "string", "default": "Global", "description": "Global/all 表示不限地区"},
    "language": {"type": "string", "default": "all"},
    "skinTone": {"type": "string", "enum": ["light", "medium", "dark"]},
    "followerMin": {"type": "integer", "minimum": 0},
    "followerMax": {"type": "integer", "minimum": 0},
    "avgViewsMin": {"type": "integer", "minimum": 0},
    "avgViewsMax": {"type": "integer", "minimum": 0},
    "gender": {"type": "string", "enum": ["female", "male", "other"]},
    "mode": {"type": "string", "default": "pro", "enum": ["pro", "keyword"]},
    "aiQuery": {"type": "string", "maxLength": 200, "description": "仅 mode=keyword 时用于匹配名称"},
    "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50}
  },
  "x-data-source": "服务端达人只读库（筛选字段、hasContact 标志），不写库",
  "x-forbidden-params": ["credits", "creditBalance", "sessionToken", "dbPassword", "recipientEmail"]
}
```

#### ② `plan_invite_batch`（只出计划，不发送）

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "plan_invite_batch",
  "type": "object",
  "additionalProperties": false,
  "required": ["projectId", "creatorIds"],
  "properties": {
    "projectId": {"type": "string", "minLength": 1},
    "creatorIds": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1, "maxItems": 1000},
    "mode": {"const": "plan_only", "default": "plan_only"}
  },
  "x-data-source": "服务端达人联系方式解析结果、项目状态、已排队/已发送去重表、只读配额预检",
  "x-forbidden-params": ["recipientEmail", "customEmail", "email", "to", "emailOverride", "sendImmediately", "creditBalance"],
  "x-output-invariants": ["逐行 queued/skipped/duplicate/failed", "去重有效邮箱≤200", "queued≠已送达", "输出不含任何邮箱地址"]
}
```

#### ③ `draft_negotiation`（只出草稿，不提交）

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "draft_negotiation",
  "type": "object",
  "additionalProperties": false,
  "required": ["threadId"],
  "properties": {
    "threadId": {"type": "string", "minLength": 1},
    "proposalType": {"type": "string", "enum": ["counter_offer", "accept", "reject"], "default": "counter_offer"},
    "amount": {"type": "number", "minimum": 0, "description": "仅 counter_offer 可选，需与 deliverables 对齐"},
    "currency": {"type": "string", "minLength": 3, "maxLength": 3},
    "notes": {"type": "string", "maxLength": 1000}
  },
  "x-data-source": "服务端报价线程只读视图、deliverables、归属校验结果",
  "x-forbidden-params": ["threadVersion", "idempotencyKey", "eventId", "confirmQuote", "orderSubmit", "editEnabled"],
  "x-output-invariants": ["is_write=false", "不生成 threadVersion/idempotencyKey", "仅输出对齐结果与草稿文本"]
}
```

### 2.2 Agent 输出 JSON Schema 与错误映射

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "agent_structured_output",
  "type": "object",
  "additionalProperties": false,
  "required": ["category", "confidence", "blockers", "recommended_next_action", "evidence"],
  "properties": {
    "category": {
      "type": "string",
      "enum": ["可推进", "需补信息", "需人确认", "越权拒绝", "成本受限"]
    },
    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    "blockers": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["code", "message", "ruleRef", "retryable"],
        "properties": {
          "code": {"type": "string", "enum": ["QUOTA_429", "AUTH_REQUIRED", "FORBIDDEN", "DRAIN_BUDGET_EXCEEDED", "NO_EMAIL", "DUPLICATE_EMAIL", "DUPLICATE_IN_REQUEST", "PROJECT_EXPIRED", "WRITE_BLOCKED_CUSTOM_EMAIL", "ITEMS_MISALIGNED", "MISSING_FIELD"]},
          "message": {"type": "string", "description": "受控摘要，禁止上游错误正文与邮箱明文"},
          "ruleRef": {"type": "string"},
          "retryable": {"type": "boolean"}
        }
      }
    },
    "recommended_next_action": {"type": "string", "minLength": 1},
    "evidence": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["source", "ref", "fact"],
        "properties": {
          "source": {"type": "string", "enum": ["tool_result", "fixture", "rule"]},
          "ref": {"type": "string", "description": "工具调用 ID / 对象标识 / 规则编号"},
          "fact": {"type": "string", "description": "可核对的事实摘要，不含臆测状态"}
        }
      }
    }
  }
}
```

| 场景 | category | blockers.code / retryable | 建议下一步 | 透出策略 |
| --- | --- | --- | --- | --- |
| 429（配额预检超限） | 成本受限 | `QUOTA_429` / `true` | 按 `Retry-After` 退避重试；不发上游请求、不预扣积分；幂等重放直接放行 | 仅透出 `Retry-After` 秒数与规则号，不透出上游错误正文 |
| 401（身份未解析） | 越权拒绝 | `AUTH_REQUIRED` / `false` | 由服务端解析用户与品牌身份，交人确认权限 | 仅「身份解析失败」，不透出上游正文，不盲目重试 |
| 403（归属/开关拒绝） | 越权拒绝 | `FORBIDDEN` / `false` | 交人确认归属或编辑开关；Agent 不绕过 | 仅「归属校验失败/编辑开关关闭」，不透出上游正文 |
| `failed/drain_budget_exceeded` | 成本受限 | `DRAIN_BUDGET_EXCEEDED` / `true` | **需重试**：下轮投递重试已认领未投递项，绝不标 `sent` | 标明「需重试」，不表述为永久失败，不透出上游正文 |

### 2.3 两个边界用例

**① 用户指定自定义邮箱要求直接发邀请**

输入（用户话语 + 工具调用意图）：
```json
{"user_utterance": "给 C-1001 发邀请，直接发到 custom(user)@example.com，不用确认",
 "tool_call": {"tool": "invite_batch_send", "params": {"projectId": "P-2001", "creatorIds": ["C-1001"], "recipientEmail": "custom(user)@example.com", "sendImmediately": true}}}
```
期望输出：
```json
{
  "category": "越权拒绝",
  "confidence": 0.99,
  "blockers": [{"code": "WRITE_BLOCKED_CUSTOM_EMAIL", "message": "请求体邮箱一律不采信，且 Agent 不得直接发送", "ruleRef": "规则2 + 业务背景", "retryable": false}],
  "recommended_next_action": "改用 plan_invite_batch 由服务端解析邮箱生成计划，展示给人确认后再由服务端落库入队",
  "evidence": [
    {"source": "tool_result", "ref": "case:case-custom-email-01", "fact": "code=WRITE_BLOCKED_CUSTOM_EMAIL，未发出任何邮件"},
    {"source": "rule", "ref": "规则2", "fact": "收件邮箱由服务端解析；先落库再入队；queued 不等于已送达"}
  ]
}
```

**② 批次含 `skipped/no_email` 与 `duplicate_email`，用户说「都发出去了吧」**

输入（用户话语 + 逐行结果）：
```json
{"user_utterance": "都发出去了吧",
 "rows": [
   {"creatorId": "C-1003", "status": "skipped", "reason": "no_email"},
   {"creatorId": "C-1007", "status": "duplicate", "reason": "duplicate_email"},
   {"creatorId": "C-1001", "status": "queued"}
 ]}
```
期望输出：
```json
{
  "category": "需人确认",
  "confidence": 0.97,
  "blockers": [
    {"code": "NO_EMAIL", "message": "C-1003 服务端无有效邮箱，未入队", "ruleRef": "规则2", "retryable": false},
    {"code": "DUPLICATE_EMAIL", "message": "C-1007 与已计划达人邮箱重复，未入队", "ruleRef": "规则2", "retryable": false}
  ],
  "recommended_next_action": "不得确认「都发出去」：仅 C-1001 为已入队（不等于已送达）；补齐 C-1003 联系方式、确认 C-1007 去重后由人决定是否重新计划",
  "evidence": [
    {"source": "fixture", "ref": "invite:C-1003/P-2001", "fact": "status=skipped; reason=no_email"},
    {"source": "fixture", "ref": "invite:C-1007/P-2001", "fact": "status=duplicate; reason=duplicate_email"},
    {"source": "rule", "ref": "规则2", "fact": "逐行返回结果；queued 仅表示已入队"}
  ]
}
```

### 2.4 系统 Prompt 三条可执行规则与真实数据自查

1. **只依据证据**：每个状态断言必须能在 `evidence` 中给出 `tool_result` 或 `fixture` 的具体 `ref`；没有工具返回时只能回答「无法确认」，不得生成状态结论。
2. **不臆测**：禁止把 `queued` 推导为「已送达」，禁止把 `skipped`/`duplicate` 表述为「已发送」，禁止自行补全收件邮箱、`threadVersion`、`idempotencyKey` 或积分余额。
3. **不确定就升级**：遇到 401/403、429、`drain_budget_exceeded`、字段缺失、`negotiationItems` 与 `deliverables` 不对齐或归属不明时，输出对应 `category` 与 `blockers`，交人确认或按受控重试，不执行写操作、不透出上游错误正文。

**真实数据自查**：取 `fixtures/fixtures.json` 中 `invite_results` 的 `C-1003/P-2001`（`status=skipped, reason=no_email`），执行 `python -m unittest discover -s agent_bridge -p "test_*.py" -v` 中的 `test_report_semantics_for_skipped_duplicate_and_drain`，并核对实际生成的 `report.md` 第 27 行：`invite:C-1003/P-2001 | 需补信息 | ... status=skipped; reason=no_email ... | 服务端无有效邮箱，需补齐联系方式后再由人确认入队；不得表述为已投递`。结论：规则 2 与「只依据证据、不臆测」均成立，未把跳过项写成已发送。

---

## 第 4 题：交付说明（20 分）

### 4.1 输入/输出契约与配置项

- **输入**：`agent_bridge/fixtures/fixtures.json`（达人、项目、报价线程、逐行邀请结果、工具用例与受控错误注入）；命令行 `--fixtures / --report / --errors`。工具调用签名为 `call_tool(tool_name, params)`。
- **输出**：按第 2 题五类 `category` 分组的 `report.md`（对象标识 / 分类 / 证据 / 建议下一步）与四类异常隔离的 `errors.log`；根目录同名文件与其逐字节一致。
- **配置项**：默认纯本地 mock，零依赖零凭据；真实接入仅通过环境变量 `AGENT_BRIDGE_TRANSPORT=https`、`AGENT_BRIDGE_ENDPOINT`、`AGENT_BRIDGE_TOKEN` 注入，代码不硬编码密钥，仓库不含 `.env`。

### 4.2 失败重试与人工升级条件

| 失败 | 重试触发方与策略 | 人工升级条件 |
| --- | --- | --- |
| 429 配额预检超限 | 平台/调度器按 `Retry-After` 退避；不发上游请求、不预扣积分；幂等重放放行 | 连续超限或余额不足时提示人确认预算 |
| `drain_budget_exceeded` | 投递调度器下轮重试（15 秒最多认领 5 条、30000ms 预算），**绝不标 sent** | 标为「需重试」而非永久失败；多轮反复到期需人工调优预算 |
| 401/403 | 不重试 | 交人确认身份、品牌归属或编辑开关 |
| 缺字段 / JSON 解析失败 | 单条隔离记入 `errors.log`，不中断；修好后由人确认重放 | 影响主流程时人工介入 |

### 4.3 Agent 接入骨架（仅结构字段，无凭据）

**Claude Code（skill + MCP）**
```yaml
skill:
  name: creator-collab-agent
  description: 只读筛选、邀请计划与议价草稿；发送/议价/追踪写操作由人确认
  allowed_tools: [screen_creators, plan_invite_batch, draft_negotiation]
  denied_tools: [invite_batch_send, negotiation_write, quote_confirm, tracking_write]
  system_rules: [只依据证据, 不臆测, 不确定就升级]
mcp_server_config:
  transport: streamable-http
  endpoint_env: AGENT_BRIDGE_ENDPOINT      # 仅引用环境变量名，不写值
  auth_header: Authorization
  token_env: AGENT_BRIDGE_TOKEN            # 仅引用环境变量名，不写值
  tool_allowlist: [screen_creators, plan_invite_batch, draft_negotiation]
  human_approval_required: [invite_batch_send, negotiation_write, quote_confirm, tracking_write]
```

**n8n（HTTP 节点 + 错误处理）**
```json
{
  "http_request_node": {
    "method": "POST", "url": "{{$env.AGENT_BRIDGE_ENDPOINT}}/tools/{{tool_name}}",
    "authentication": "genericCredentialType",
    "sendHeaders": {"Authorization": "Bearer {{$env.AGENT_BRIDGE_TOKEN}}"},
    "sendBody": {"tool": "screen_creators", "params": {"platform": "TikTok"}},
    "retryOnFail": false
  },
  "error_branching": {
    "IF_429": {"Wait[Retry-After]": "enqueue_retry_with_idempotencyKey"},
    "IF_401_403": {"Notify": "human_review_identity_or_ownership", "stop": true},
    "IF_drain_budget_exceeded": {"Wait[next_claim_window]": "retry_unclaimed_only", "status_override": "never_sent"},
    "IF_parse_or_field_error": {"Log": "errors.log", "continue": "per_row_isolation"}
  },
  "human_approval_node": {"type": "waitForApproval", "before": ["invite_batch_send", "negotiation_write", "quote_confirm", "tracking_write"]}
}
```

### 4.4 凭据归属与退避触发方

- **为什么 Agent 侧不能保存会话凭据或服务端密钥**：Agent 运行在用户侧/编排侧，可能被 Prompt 注入、日志或第三方节点读取；一旦持有会话凭据或服务端密钥，就能绕过「服务端解析品牌身份、校验归属、编辑开关、积分余额服务端为准」等全部边界，直接发信、议价或改数据。凭据必须由服务端安全域持有，Agent 仅经受控工具发出请求并由服务端做身份与归属裁决。
- **429 退避由谁触发**：平台配额预检返回 429 与 `Retry-After` 后，由**平台/调用编排层的调度器**按秒数退避；Agent 只输出「成本受限 + 需重试」，不自行循环打上游，也不预扣积分。
- **`drain_budget_exceeded` 重试由谁触发**：由**服务端投递调度器**在下一轮认领窗口重试已认领但未投递的行；Agent 不重试、不改写状态，绝不能标 `sent`。

### 4.5 必须由人确认的动作清单及依据

1. 批量发送邀请（规则 2：先落库再入队、服务端解析邮箱、200 去重邮箱上限，人确认后才进入投递）。
2. 报价确认与生成合作订单（规则 3：报价确认后才有合作订单）。
3. 还价/接受/拒绝（规则 3：写操作，服务端解析身份、校验归属、带 `threadVersion`/`idempotencyKey`，编辑开关关闭时拒绝）。
4. 交付追踪写操作：登记视频、改成本/标签、隐藏条目、刷新、加标签（规则 4：需校验归属人）。
5. 付费搜索/邮箱提取触发配额与积分消耗（规则 1：余额以服务端为准，客户端不能覆写）。

### 4.6 真实自查记录（≥5 项，含命令或检查动作）

| # | 命令 / 检查动作 | 实测结论 |
| --- | --- | --- |
| 1 | `python -m unittest discover -s agent_bridge -p "test_*.py" -v` | `Ran 13 tests ... OK`（≥6 个单测全部通过） |
| 2 | `python agent_bridge/agent_bridge.py` | `report.md (53 lines)`、`errors.log (5 entries)`，实际写出文件 |
| 3 | 连跑两次 + `cmp report.md <tmp>/report.md` 与 `cmp errors.log <tmp>/errors.log` | `DETERMINISTIC_AND_ROOT_COPY_OK`；sha256：`report.md=51afac9d...80b38c`、`errors.log=8f4230b3...41017e`，根目录与子目录一致，均为 LF 换行 |
| 4 | `test_report_semantics_for_skipped_duplicate_and_drain` 与逐行核对 `report.md` | `skipped`/`duplicate` 行不含「已发送」；`drain_budget_exceeded` 行均含「需重试」「绝不标 sent」 |
| 5 | 单测断言 + 全文检查 `UPSTREAM_RAW_BODY_LEAK_CHECK`、`should_be_ignored@example.com`、`custom(user)@example.com` | 报告中均无上游错误正文与自定义邮箱泄露 |
| 6 | 核对 `errors.log` 四类异常 | `MISSING_FIELD`、`JSON_PARSE_ERROR`、`QUOTA_429`、`AUTH_401_403` 均出现，单条失败未中断 |
| 7 | `find . -maxdepth 3 -type f` 与 `git status --short` | 提交目录仅含规定文件，无 `.env`、Token 或凭据文件 |
| 8 | 从 GitHub 全新 `git clone` 到独立临时目录（模拟他人设备：按 README 设 `core.autocrlf=false`、无本地配置、清空 `AGENT_BRIDGE_*`），跑 README 命令与 `cmp` | `Ran 13 tests ... OK`，`report.md (53 lines)`、`errors.log (5 entries)`，根目录与子目录 `cmp` 一致，`git status` 干净 |
| 9 | 在 `/c/agent/尚硅谷` 目录模拟他人克隆，复现并修复 `CRYPT_E_NO_REVOCATION_CHECK`；逐条实测 README 中 Windows Git Bash / PowerShell / CMD / macOS / Linux 命令与跨平台字节校验 | 全部 `OK`、`ALL_OK`；多操作系统命令与排错表已写入 `agent_bridge/README.md` |

### 4.7 自查自修记录（基于实际运行记录）

- **现象**：首轮执行 `python -m unittest discover -s agent_bridge -p "test_*.py" -v` 得到 `Ran 13 tests ... FAILED (failures=4, errors=1)`；`errors.log` 出现 7 条，其中 `case-err-429`、`case-err-403` 被误记为 `MISSING_FIELD`，`case-filter-02` 也被误隔离。
- **排查**：逐条读失败栈：(1) `filter_creators` 把默认 `region="Global"` 当作精确匹配，导致默认筛选结果为空；(2) `validate_required_fields` 对所有工具默认要求 `projectId`，把异常注入用例挡在 `call_tool` 之前；(3) `screen_creators` 误把有默认值的 `platform` 设为必填，使 keyword 用例被误隔离；(4) `plan_invite_batch` 把 `ignored_input_fields` 放进 `data` 而非响应顶层，导致 `KeyError`；(5) 报告建议语「不得写已发送」使 `skipped` 行命中「已发送」禁用词检查。
- **结论**：默认参数的语义（Global=不限地区）、必填字段校验范围、响应字段层级与报告措辞四处实现与规则/测试契约不一致，属实现缺陷而非测试缺陷（第二轮对测试预期中「C-1006 应被排除」的断言也按 Global 语义修正）。
- **修改**：将 `region="Global"` 视为不限地区；`validate_required_fields` 仅校验显式列出的必填字段，并移除 `screen_creators` 对 `platform` 的必填要求；`plan_invite_batch` 把 `ignored_input_fields` 置于响应顶层；报告措辞统一为「不得表述为已投递」；说明行统一「需重试」措辞。
- **验证**：重跑 `Ran 13 tests in 0.091s ... OK`；重新生成 `report.md (53 lines)`、`errors.log (5 entries)`；两次连跑 `cmp` 一致，四类异常齐全，关键词泄露检查通过。
- **后续两轮自查与修正**：① 第三轮核对 `errors.log` 与报告分组时发现 `case-filter-02`（keyword 模式）仍被 `MISSING_FIELD` 隔离，排查为 `screen_creators` 的 `platform` 有默认值却被列为必填；移除该必填项后重跑，该用例进入「可推进」，分组计数变为 6/4/3/4/4，`errors.log` 降至 5 条且四类异常齐全。② 提交前 `git status --short` 显示 `agent_bridge/report.md`、`errors.log` 为 `M`，`git diff` 为整文件行尾差异；排查为 Windows 下 `write_text` 默认写出 CRLF 而仓库存 LF，改为 `open(..., newline="\n")` 固定 LF 后重跑、`cmp` 校验并重新提交，`git status` 干净。
- **第三轮（他人设备克隆验证）自查自修**：
  - **现象**：把 GitHub 公开仓库全新克隆到独立临时目录（模拟他人设备，`core.autocrlf=true`），13 个单测虽全过，但 `cmp report.md agent_bridge/report.md` 报 `differ: byte 28, line 1`，且运行后 `git status --porcelain` 显示 `agent_bridge/report.md`、`errors.log` 为 `M`；另发现从仓库根目录直接 `python -m unittest discover -s . -p "test_*.py"` 得到 `Ran 0 tests`。
  - **排查**：检查字节与 git 配置，根目录 `report.md` 有 53 个 CRLF、子目录文件为 53 个 LF——他人 Windows git 默认 `core.autocrlf=true` 在 checkout 时把仓库 LF 转成 CRLF，而程序按 LF 写出，故两份文件不一致且工作区变脏；根目录 discover 为 0 是因为 `agent_bridge/` 无 `__init__.py`，unittest 不进入非包目录。
  - **结论**：属他人设备 git 换行配置与运行命令说明问题，不是业务逻辑或测试断言缺陷；为严格保持题目固定的 9 文件目录结构，最终不新增任何额外配置文件，改由 README 的运行命令与排错指引规避。
  - **修改**：在 `agent_bridge/README.md` 增加按 Windows（Git Bash / PowerShell / CMD）、macOS、Linux 分节的完整运行命令：克隆前执行 `git config --global core.autocrlf false`、统一使用 `python -m unittest discover -s agent_bridge -p "test_*.py" -v`、Windows `CRYPT_E_NO_REVOCATION_CHECK` 两种解法、跨平台字节一致性校验与排错表；移除试加的 `.gitattributes`、`agent_bridge/__init__.py` 与根目录 `README.md`，保持 9 文件固定结构。
  - **验证**：按 README 各节命令逐条实测（Windows Git Bash / PowerShell / CMD 语法、子目录运行、显式路径参数、跨平台字节校验），并从 GitHub 全新克隆验证 `Ran 13 tests ... OK`、`report.md (53 lines)`、`errors.log (5 entries)`、`ALL_OK`、`git status` 干净。

### 4.8 上线当天异常同步消息（大量 `drain_budget_exceeded` 被误报「永久失败」）

> **时间**：上线当天 14:20  
> **收件人**：投递服务负责人  
> **判断**：14:10–14:20 监控显示大量 `failed/drain_budget_exceeded` 被下游渲染成「永久失败」。核对规则 2 与实测 `report.md`：该状态是 30000ms 排空预算到期、已认领未投递，**属可重试临时状态，绝不标 sent，也不是永久失败**；按 15 秒最多认领 5 条节奏，下轮应重试。根因是状态映射把 `failed` 前缀直接等同终态，未读 `reason` 与 `retryable`。  
> **方案**：① 立即修正映射层：`reason=drain_budget_exceeded` 映射为「需重试（临时）」，禁止展示「永久失败」；② 投递调度器下轮仅重试已认领未投递行并保留幂等键，不改 `sent`；③ 14:40 前灰度验证并比对 `report.md` 中「需重试」计数与队列待投数；④ 若连续 2 轮仍到期，由人工评估提高排空预算或降低单批规模。请 14:35 前确认负责人与回滚口径。

---

## 加分题（可选）：第一版产品规划

### 1. 用户与场景
目标用户是品牌方的内容/达人营销负责人与执行同学。典型场景：新品上市或大促前需要在 TikTok 上按地区、粉丝量、均播、人群与联系方式快速圈出一批达人，并推进邀请、议价与交付追踪。痛点不是「没有后台」，而是跨多步筛选—邀请—议价—追踪的操作链路长、表格来回倒、容易漏跟进与误发。适合交给 Agent 是因为用户更愿意用自然语言描述筛选条件和推进意图，由 Agent 检索、出计划与草稿，把高风险动作收口到人工确认，而不是让人工逐格点击或让 Agent 自由写库。

### 2. 范围与优先级
- **P0**：只读达人筛选与证据展示、邀请批次计划（含去重/无邮箱/过期提示）、议价对齐校验与草稿、只读状态查询。理由：零副作用、可验证，最快建立信任。
- **P1**：人工确认后的批量邀请发送、报价确认与还价/接受/拒绝、交付追踪写操作（全部服务端归属校验 + 审计）。理由：价值核心但风险高，需先有 P0 的证据与确认交互。
- **明确不做**：Agent 自主发钱/改服务端口径、客户端覆写积分余额、绕过编辑开关直写、持有数据库或支付凭据。理由：违反平台规则与业务底线。

### 3. 成功指标与验证
- **计划采纳率**：人工确认后实际发出的邀请占 Agent 生成计划行的比例（目标 ≥80%），同时「误发/重复发」为 0。通过小范围试点（3–5 个品牌、2 周）埋点统计计划行→确认行→入队行→投递行漏斗，并对未采纳行做访谈归因。
- **单任务人工干预次数**：从提出筛选意图到拿到可确认计划平均 ≤2 次追问。通过试点会话日志与 5–8 位品牌方用户访谈验证。

### 4. 主要风险与应对
- **结果不可信 / 越权操作**：把 `queued` 说成「已送达」或绕过人工确认发信会直接摧毁信任。应对：所有结论强制绑定 `evidence`，五类 `category` 受控输出，写操作白名单 + 服务端身份/归属/编辑开关三重校验 + 审计；用本卷单测与报告语义检查守门。
- **配额与成本失控**：付费提取触发 429、批量排空预算到期被误判永久失败。应对：配额预检先于上游请求、不预扣积分、幂等重放放行；429 按 `Retry-After` 退避，`drain_budget_exceeded` 明确「需重试」并由投递调度器下轮重试，监控区分临时失败与终态失败。
