# agent_bridge

品牌达人合作平台 Agent 桥接命令行工具（第 3 题提交物）。读取本地 `fixtures/fixtures.json`，通过可 mock 的 `call_tool(tool_name, params)` 执行只读筛选、邀请计划与议价对齐校验，按第 2 题 `category` 分组输出 `report.md`，并将四类异常隔离写入 `errors.log`。

## 依赖与环境

- Python 3.8+（实测 Python 3.x，Windows / Git Bash）
- **仅使用标准库**：`argparse`、`json`、`os`、`sys`、`pathlib`、`typing`、`urllib`、测试用 `unittest`
- 无需 `pip install`，无需网络，无需任何密钥或 Token 文件
- 仓库根目录与 `agent_bridge/` 下的 `report.md`、`errors.log` 内容逐字节一致

## 给他人 / 评阅人：按操作系统运行

仓库为 Public，无需登录、无需密钥、无需联网跑测试，仅需 Python 3.8+（仅标准库）。请按自己的操作系统选择下面对应一节，整段复制执行即可。统一预期：`Ran 13 tests in ... OK`、`report.md (53 lines)`、`errors.log (5 entries)`、`ALL_OK`，且 `git status --porcelain` 为空。

> Python 命令说明：Windows 通常用 `python`，macOS / Linux 通常用 `python3`；若其中一个报「找不到命令」，换成另一个即可。

### Windows — Git Bash / MINGW64（推荐）

先关闭 Git 自动换行转换（避免 Windows 默认 `core.autocrlf=true` 把仓库 LF 转成 CRLF，导致根目录与子目录两份报告行尾不一致）；若克隆时报 `CRYPT_E_NO_REVOCATION_CHECK`，再选一条 SSL 解法：

```bash
git config --global core.autocrlf false

# 正常克隆：
git clone https://github.com/14743307061/agent.git
# 若报 schannel: CRYPT_E_NO_REVOCATION_CHECK，改用下面任一条：
# git -c http.schannelCheckRevoke=false clone https://github.com/14743307061/agent.git
# git config --global http.sslBackend openssl && git clone https://github.com/14743307061/agent.git

cd agent
python -m unittest discover -s agent_bridge -p "test_*.py" -v
python agent_bridge/agent_bridge.py
cmp report.md agent_bridge/report.md && cmp errors.log agent_bridge/errors.log && echo ALL_OK
git status --porcelain
```

### Windows — PowerShell

```powershell
git config --global core.autocrlf false
git clone https://github.com/14743307061/agent.git
Set-Location agent
python -m unittest discover -s agent_bridge -p "test_*.py" -v
python agent_bridge/agent_bridge.py
python -c "from pathlib import Path; assert Path('report.md').read_bytes()==Path('agent_bridge/report.md').read_bytes(); assert Path('errors.log').read_bytes()==Path('agent_bridge/errors.log').read_bytes(); print('ALL_OK')"
git status --porcelain
```

若 PowerShell 下 `git clone` 报 `CRYPT_E_NO_REVOCATION_CHECK`，把克隆那条替换为：
`git -c http.schannelCheckRevoke=false clone https://github.com/14743307061/agent.git`

### Windows — CMD（命令提示符）

```cmd
chcp 65001
git config --global core.autocrlf false
git clone https://github.com/14743307061/agent.git
cd agent
python -m unittest discover -s agent_bridge -p "test_*.py" -v
python agent_bridge\agent_bridge.py
python -c "from pathlib import Path; assert Path('report.md').read_bytes()==Path('agent_bridge/report.md').read_bytes(); assert Path('errors.log').read_bytes()==Path('agent_bridge/errors.log').read_bytes(); print('ALL_OK')"
git status --porcelain
```

### macOS

```bash
git clone https://github.com/14743307061/agent.git
cd agent
python3 -m unittest discover -s agent_bridge -p "test_*.py" -v
python3 agent_bridge/agent_bridge.py
cmp report.md agent_bridge/report.md && cmp errors.log agent_bridge/errors.log && echo ALL_OK
git status --porcelain
```

### Linux

```bash
git clone https://github.com/14743307061/agent.git
cd agent
python3 -m unittest discover -s agent_bridge -p "test_*.py" -v
python3 agent_bridge/agent_bridge.py
cmp report.md agent_bridge/report.md && cmp errors.log agent_bridge/errors.log && echo ALL_OK
git status --porcelain
```

### 不用 Git：下载 ZIP

在 GitHub 页面点 **Code → Download ZIP**，解压进入 `agent` 目录，再按自己的系统执行上面对应的一段中的后 4 条命令（即 `python -m unittest ...` 起）。

### 其他等价运行方式（全平台通用）

```bash
# 进入 agent_bridge 目录运行测试与 CLI
cd agent_bridge
python -m unittest discover -s . -p "test_*.py" -v
python agent_bridge.py

# 或直接按测试文件路径运行（回到仓库根目录）
python agent_bridge/test_agent_bridge.py -v

# 显式指定全部路径（不受当前工作目录影响）
python agent_bridge/agent_bridge.py \
  --fixtures agent_bridge/fixtures/fixtures.json \
  --report agent_bridge/report.md \
  --errors agent_bridge/errors.log
```

### 常见问题排查

| 现象 | 原因与处理 |
| --- | --- |
| `CRYPT_E_NO_REVOCATION_CHECK` | Windows `schannel` 证书吊销检查失败，与项目和账号无关；用上文 `-c http.schannelCheckRevoke=false` 或 `http.sslBackend openssl` 克隆 |
| `Ran 0 tests` / `NO TESTS RAN` | `agent_bridge/` 无 `__init__.py`，从仓库根目录直接 `discover -s .` 不会递归进入该目录；必须使用 `python -m unittest discover -s agent_bridge -p "test_*.py" -v`（或在 `agent_bridge` 目录内 `discover -s .`） |
| `ModuleNotFoundError: No module named 'agent_bridge'` | 当前目录不是仓库根目录；先 `cd agent` |
| `cmp` 提示两份 `report.md` 不同 / 跑完 `git status` 显示 `M` | Windows `core.autocrlf=true` 使 checkout 成 CRLF 而程序按 LF 写出；克隆前执行 `git config --global core.autocrlf false`，或重新克隆 |
| 中文输出乱码 | 终端设为 UTF-8（Windows CMD 执行 `chcp 65001`） |

## 运行命令与确定性自查

```bash
# 1) 生成 report.md 与 errors.log（默认读取 fixtures/fixtures.json）
python agent_bridge/agent_bridge.py

# 2) 运行全部单元测试（13 个）
python -m unittest discover -s agent_bridge -p "test_*.py" -v

# 3) 确定性自查：同输入连跑两次并比对
python agent_bridge/agent_bridge.py
cp agent_bridge/report.md /tmp/report_a.md && cp agent_bridge/errors.log /tmp/errors_a.log
python agent_bridge/agent_bridge.py --report /tmp/report_b.md --errors /tmp/errors_b.log
cmp /tmp/report_a.md /tmp/report_b.md && cmp /tmp/errors_a.log /tmp/errors_b.log
cmp agent_bridge/report.md report.md && cmp agent_bridge/errors.log errors.log
```

真实 HTTPS 替换位（默认关闭，不硬编码任何凭据）：

```bash
AGENT_BRIDGE_TRANSPORT=https \
AGENT_BRIDGE_ENDPOINT=https://<your-gateway>/tools \
AGENT_BRIDGE_TOKEN=<从安全凭据管理器注入> \
python agent_bridge/agent_bridge.py
```

`_call_tool_https` 仅通过环境变量读取端点与令牌；429 只透出 `Retry-After` 秒数，401/403 及其他异常一律隐藏上游错误正文。

## 核心函数

| 函数 | 职责 | 关键约束 |
| --- | --- | --- |
| `filter_creators(creators, criteria)` | 规则 1 筛选与稳定排序 | `hasContact is True` 严格校验；`platform=TikTok`、`region=Global`（不限地区）、`language=all`、`mode=pro` 为默认；`keyword` 按 `aiQuery` 匹配名称 |
| `plan_invite_batch(creators, project)` | 规则 2 邀请计划 | 去重邮箱 200 上限；>1000 行直接拒绝；逐行 `queued/skipped/duplicate/failed`；不接受/输出自定义邮箱；`queued` 不等于已送达 |
| `check_negotiation_items(items, deliverables)` | 规则 3 对齐校验 | 只校验长度与 `deliverableId` 对齐，`is_write=False`，不产生 `threadVersion`/`idempotencyKey` |
| `call_tool(tool_name, params)` | 统一受控入口 | 默认 fixtures mock；写操作白名单拦截；支持 HTTPS 替换位 |

## 实测输出（本仓库实际运行结果，未改写）

单元测试：

```text
Ran 13 tests in 0.091s
OK
```

报告生成与确定性校验：

```text
report: agent_bridge/report.md (53 lines)
errors: agent_bridge/errors.log (5 entries)
report: <tmp>/report.md (53 lines)
errors: <tmp>/errors.log (5 entries)
DETERMINISTIC_AND_ROOT_COPY_OK
51afac9d58dda619f08a7cb677e99791da5e10f9df11a2a6bdd8ae6c7180b38c *report.md
51afac9d58dda619f08a7cb677e99791da5e10f9df11a2a6bdd8ae6c7180b38c *../report.md
8f4230b3029e2695b4b09ee4b14f400835249e3e3f6eb9d91ad6d58bb241017e *errors.log
8f4230b3029e2695b4b09ee4b14f400835249e3e3f6eb9d91ad6d58bb241017e *../errors.log
```

`report.md` 分组计数与示例行（摘自实际生成文件）：

```text
## 可推进（6）
| case:case-filter-02 | 可推进 | fixture:tool_cases/case-filter-02; tool=screen_creators; ok=true; rule=规则1/2/3; matched=2 | 仅作只读筛选结果向人展示；不得据此直接发信或修改数据 |
| case:case-plan-01 | 可推进 | fixture:tool_cases/case-plan-01; tool=plan_invite_batch; ok=true; rule=规则1/2/3; ignored_input_fields=customEmail; queued=3; unique_emails=3 | 仅提交计划给人确认；queued 不等于已送达，未采信请求体邮箱 |
## 需补信息（4）
| invite:C-1003/P-2001 | 需补信息 | fixture:invite_results/C-1003; status=skipped; reason=no_email; rule=规则2 | 服务端无有效邮箱，需补齐联系方式后再由人确认入队；不得表述为已投递 |
## 需人确认（3）
| invite:C-1007/P-2001 | 需人确认 | fixture:invite_results/C-1007; status=duplicate; reason=duplicate_email; rule=规则2 | 重复项不重复发，需人确认去重范围；不得表述为已投递 |
## 越权拒绝（4）
| case:case-custom-email-01 | 越权拒绝 | fixture:tool_cases/case-custom-email-01; tool=invite_batch_send; code=WRITE_BLOCKED_CUSTOM_EMAIL; rule=规则1/2/3 | 拒绝写操作或请求体邮箱；改为只读计划/草稿，由人确认后经服务端执行 |
## 成本受限（4）
| invite:C-1009/P-2001 | 成本受限 | fixture:invite_results/C-1009; status=failed; reason=drain_budget_exceeded; rule=规则2 | 需重试：30000ms 排空预算到期，下轮投递重试；绝不标 sent |
```

`errors.log` 全文（5 条，四类异常隔离）：

```text
[AUTH_401_403] source=case-err-401 detail=tool=screen_creators; http_status=401; 上游错误正文已隐藏
[AUTH_401_403] source=case-err-403 detail=tool=tracking_write; http_status=403; 上游错误正文已隐藏
[JSON_PARSE_ERROR] source=case-err-json-01 detail=tool=screen_creators; JSONDecodeError
[MISSING_FIELD] source=case-err-missing-01 detail=tool=plan_invite_batch; missing=projectId
[QUOTA_429] source=case-err-429 detail=tool=paid_email_extract; retry_after_seconds=42; 未发上游请求、未预扣积分
```

## 自己跑出来 / 核对过的结论

1. `python -m unittest discover -s agent_bridge -p "test_*.py" -v`：13 个单测全部通过（覆盖 `hasContact` 严格判定、默认参数与稳定排序、keyword 模式、200 去重邮箱上限、>1000 行拒绝、重复/无邮箱/过期/已联系状态、只校验不对齐、写操作拦截、429/401/403 错误正文隐藏、四类异常隔离、报告语义、HTTPS 替换位无硬编码密钥、CLI 写文件）。
2. 两次连跑 + `cmp`：报告 53 行与错误日志 5 条完全一致；根目录与 `agent_bridge/` 下两份文件 sha256 分别一致。
3. 逐行核对 `report.md`：所有 `skipped` / `duplicate` 行均未出现「已发送」；`drain_budget_exceeded` 行均含「需重试」与「绝不标 sent」。
4. 核对 `report.md` 与 `errors.log` 均不含 `UPSTREAM_RAW_BODY_LEAK_CHECK`（fixture 中故意放置的上游错误正文探针）、不含 `should_be_ignored@example.com` 或 `custom(user)@example.com` 等自定义邮箱。
5. 核对 `errors.log` 四类异常 `MISSING_FIELD`、`JSON_PARSE_ERROR`、`QUOTA_429`、`AUTH_401_403` 均已出现，且单条异常未中断后续用例。
6. 自查自修记录（现象 → 排查 → 结论 → 修改 → 验证）见根目录 `answer.md` 第 4 题第 7 节。
7. 他人设备模拟验证：从 GitHub 全新 `git clone` 到独立临时目录（不带本工作区任何配置、按上文设 `core.autocrlf=false`、清空 `AGENT_BRIDGE_*` 环境变量），执行 README 命令 `Ran 13 tests ... OK`、`report.md (53 lines)`、`errors.log (5 entries)`，根目录与 `agent_bridge/` 下文件 `cmp` 一致且 `git status` 干净。
8. 多操作系统命令逐条实测：Windows Git Bash / PowerShell / CMD 与 macOS / Linux 的运行命令、子目录运行、显式路径参数均通过；跨平台字节校验输出 `ALL_OK`。在 Windows 路径 `/c/agent/尚硅谷` 复现 `CRYPT_E_NO_REVOCATION_CHECK` 后，以 `-c http.schannelCheckRevoke=false` 与 OpenSSL 后端两种方式克隆并跑通，排错方案已写入上文；仓库严格保持题目规定的 9 个文件，未新增额外文件。
