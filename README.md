# 技术实习生（AI Agent 研发工具方向）笔试答卷

GitHub 公开仓库：https://github.com/14743307061/agent

## 提交物导航

| 路径 | 内容 |
| --- | --- |
| `answer.md` | 第 1、2、4 题正文与加分题（含真实自查与自修记录） |
| `agent_bridge/` | 第 3 题代码、fixtures、单元测试、README、实测报告与错误日志 |
| `report.md` / `errors.log` | 与 `agent_bridge/` 下同名文件逐字节一致，便于快速评阅 |

## 快速开始（别人拉取后一键验收）

仅需 Python 3.8+（仅标准库，无需 `pip install`、无需密钥、无需联网跑测试）：

```bash
git clone https://github.com/14743307061/agent.git
cd agent
python -m unittest discover -s agent_bridge -p "test_*.py" -v
python agent_bridge/agent_bridge.py
python -c "from pathlib import Path; assert Path('report.md').read_bytes()==Path('agent_bridge/report.md').read_bytes(); assert Path('errors.log').read_bytes()==Path('agent_bridge/errors.log').read_bytes(); print('ALL_OK')"
```

预期输出：`Ran 13 tests ... OK`、`report.md (53 lines)`、`errors.log (5 entries)`、`ALL_OK`，且 `git status --porcelain` 为空。

### Windows 上 `git clone` 报 `CRYPT_E_NO_REVOCATION_CHECK` 时

这是 Windows Git 的 `schannel` 证书吊销检查问题，与项目和账号无关，任选一种：

```bash
git -c http.schannelCheckRevoke=false clone https://github.com/14743307061/agent.git
# 或
git config --global http.sslBackend openssl
git clone https://github.com/14743307061/agent.git
```

## 更多运行方式

单元测试的 5 种命令、CLI 的 4 种命令、ZIP 下载运行方式、跨平台一致性校验与常见问题排查表，见 **[agent_bridge/README.md](agent_bridge/README.md)**。
