# 补齐测试盲区、依赖审计和契约加固

> 给谁看：要决定下一步做什么的人和 AI。回答：测试、依赖审计和跨模块契约还缺什么、做之前要定什么。

## 补齐测试盲区（覆盖率只是仪表）

- 现在 Python 测试 196 个、总覆盖率 88%（branch 模式）：`staged.py` 81%、`staged_cli.py` 82%、`media.py` 83%，`download.py` 与 `staged_agy.py` 已分别补到 98% 与 99%。GUI 的纯逻辑单测有 55 个用例，已覆盖模块约九成行覆盖；Electron/DOM 胶水层主要靠 CI 的真实窗口 e2e。
- 主要缺口在 `staged.py` 的 `Run` 编排：调整单元边界的 `bounds()`、补截与放大的 `capture()`/`zooms()`/`zoom()`、全局部分 `m3()`、修改轮与恢复路径，以及失败和降级分支；`staged_cli.py` 的各命令行通道错误解析和 `media.py` 的异常回退也没有全部覆盖。这些分支目前没有已知缺陷，但没测到不等于没问题。
- 方向：用 `uv run pytest --cov --cov-report=term-missing` 看分支缺口，按风险补测试；不设总覆盖率门槛，不把真实 Electron/打包测试改成 mock 单测。优先给 `Run` 的编排步骤加假通道场景（沿用 `tests/test_staged.py` 的假 Channel 和状态夹具），必要时把纯决策从 `Run` 抽成可单测函数，再接回原流程；GUI 先补纯逻辑和状态转换，DOM/窗口路径仍由 e2e 覆盖。
- 做之前要定：按实际风险（哪些步骤出错代价最高）排优先级；某段编排用假通道集成测试更划算，还是先抽纯函数更划算；GUI 胶水层是否值得单独搭 DOM 测试环境（当前判断是先把逻辑抽纯，e2e 兜真实窗口）。

## 依赖审计门禁与跨模块契约加固

- 依赖：现在没有依赖审计门禁。Python 只有 `requests`、`imageio-ffmpeg`、`yt-dlp` 经 `uv.lock` 锁定；GUI 的 npm 锁文件安装时仍会报告传递依赖漏洞。AutoSlides 已有 `scripts/audit-gate.mjs`（对 `npm audit --json` 按 moderate 及以上拦截，allowlist 每条写理由）和独立的 security job；本项目还没有对应机制，也没有定期过时依赖检查。
- 方向：给 GUI 增加同类的 npm 审计门禁（按 moderate 及以上、allowlist 写明理由和复核条件），Python 选用基于 `uv.lock` 的漏洞扫描并在 CI 独立任务里按级别拦截或先只报告；豁免清单要可审计（漏洞 ID、包、理由、什么时候能删），并配合定期依赖升级。先确认噪声和豁免流程，再决定是否让审计阻断普通代码 CI。
- 跨模块契约：已有 `test_contract.py` 保证 CLI JSON 与 `gui/src/cli-types.d.ts` 一致，`import-linter` 管 Python 包内分层，GUI 边界测试管 renderer/preload。还缺 GUI 主进程、preload、renderer 三者的 IPC 通道清单一致性（preload 暴露的方法、`va.d.ts` 类型、`ipc.js` 注册的 handler/channel 对齐），以及 staged 各通道输出与 `summary_data.py`/`contract.py` 的字段约定（现有测试多是各通道分别解析）。可以加静态或启动期检查，让新增 IPC 通道或 JSON 字段漏掉一边时直接失败。
- 做之前要定：审计拦截级别与豁免审批方式（是否阻断 CI、离线/网络不可用时怎么处理）；契约检查先覆盖 IPC 还是先补各 staged 通道的 JSON 字段约定；避免重复实现已有 `test_contract.py` 和边界测试。
