# P6 研究判断延续公开 pilot 冻结与启动

2026-12-28 北京时间 · [完整冻结方案](../../../experiments/v0.5/p6_decision_pilot/README.md) · [原统计合同](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md) · [离线依据](v05-p6-research-continuity-offline-20261227.md)

## 已执行

研究源码 `898784a834f0abf672ee65094d7de94203da8c1d` 已推送 `origin/codex/v0.5-dev`。控制和评审版本 `e590a2ae2b053ab20699910422667eb805320561`。08:06:40 写入[冻结记录](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/control/freeze.json)。08:06:53 启动串行研究，批次最晚于 12 月 29 日 14:06:53 停止研究派发和执行，再完成回收与终态写入。到时、主机或供给异常均按实记录，不另开队列。

|核验项|启动时结果|
|---|---|
|源码、任务与隔离|[逐行清单与核对依据](../../../experiments/v0.5/p6_decision_pilot/inputs.md)。导出树 1,069 份文件、两题 72 个正式输入和排除别名、36 组阶段选择及 canary。个别题重复，不能估全部层的跨题变异|
|分配与资源|CVRP、Warehouse 各诊断和开放两层，每层两组三臂。A 无 O/M，B 加 O，C 再加 M。诊断各 48 次、1,800 秒，开放各 192 次、7,200 秒。研究 2,880 次，另计一次探针，批次 108,000 秒，正式阶段至多 96，独立确认 0|
|离线核验|24 槽均核原始公开题、权限和资源配置。B/C 16 槽均完成真实公开运行与检查回读。保留初次交接时点误判和旧资源配置差异。[测试日志](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/regression02.log)有 172 通过，2 项被筛除。覆盖共享故障、局部耗尽、进程回收、保留未运行行、审计和样本计算|
|供给|[路由](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/operator/execution/route.json)依次为 200、预期的 400。[唯一一次工具探针](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/operator/execution/probe.json)返回 200，输入 62、输出 18 token，08:06:57 通过。请求 gpt-6.2-sol / high，未确认后端版本或价格。首槽 08:07:03 已有成功研究响应|
|留存|冻结时 10,913,976,320 字节可用，超过 9.75 GiB 启动门槛。[测算和故障路由](../../../experiments/v0.5/p6_decision_pilot/storage.md)保留逐槽保护线、全部运行原件、候选和隔离副本。盲包另留 1.5 GiB。未删除或挪用旧实验|

## 状态与交接

这是启动快照。运行中读 [进度账](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/operator/execution/dispositions-progress.json) 和当前槽。进度已计调用仅含已结算行。活动槽的轨迹暂未计入，未结算行不是失败。用下列只读命令区分进程、主动停批和完整终态。

```bash
tmux list-panes -t scion-v05-p6-decision-pilot-20261228 -F '#{session_name} dead=#{pane_dead} status=#{pane_dead_status}'
bash scion/experiments/v0.5/p6_decision_pilot/driver.sh --status
```

执行目录为 `/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/operator/execution`。确认进程退出、`batch-terminal.json` 与 `results.json` 的全部 24 个处置相符、无活动槽后，核对每槽终态、原件、调用、正式阶段和留存。不能根据 pane 或日志末行判定成功。不得重跑探针、补位或把私有副本注入研究。

此后才可按[双评合同](../../../experiments/v0.5/p6_decision_pilot/review.md)用[制卷脚本](../../../experiments/v0.5/p6_decision_pilot/review_packet.py)和[封卷复核脚本](../../../experiments/v0.5/p6_decision_pilot/review_settle.py)处理独立评审。主表按最早合格判断独立评分。附页另从首次外显判断起，追踪测前预期、实际区分力、收到结果、明确修正解释和其后生效的行动。分别列本人、跨角色和跨 attempt，保留两人初票、猜组、分歧、无机会和未知。只由主表计算每层 m，附页不改原终点。P6 正式样本量待两份独立评审、逐项语义对账和原件核验后才可确定。E3 与 E4 尚未通过。

## 首槽结算与终态后的单次任务

08:21:59 [首槽原账](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/operator/execution/01.json)记录 40/48 次调用、4/4 正式阶段、230 次隔离求解完成。两处终态一致，轨迹与准入相符，捕获与槽末副本核对没有报错。08:25 第二槽已开始，尚无批次终态或研究评审。正式求解次数不计作研究者实收或改判。

两个只在本批生效的后台任务在研究进程之外，均未改变冻结版本、顺序、配额或研究输入。使用下列命令检查三者状态。

```bash
tmux list-panes -a -F '#{session_name} dead=#{pane_dead} status=#{pane_dead_status}' | grep 'scion-v05-p6-decision-'
```

- `scion-v05-p6-decision-terminal-20261228` 运行[终态检查](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/terminal-only.py)。仅等控制进程退出，再核 24 行结算、留存记录和盲号。只在独立评审根 `/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228` 新建一次只读盲卷。原件清单或容量检查失败时保留失败，禁止把残卷交评。
- `scion-v05-p6-decision-review-20261228` 运行[一次性评审交接](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/after-terminal.py)。等制卷进程退出后再核终态、无活动槽、已启动样本、盲包权限、磁盘和未开始评审。届时用本机独立 Codex 任务按[主持规约](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/chair.md)组织两位全新上下文评审。工作区仅为评审根，禁止恢复研究或打开新矩阵。评审使用开发侧 Codex 会话，不经 Scion 实验路由，不计入研究调用。双评在同一主机逻辑隔离。两位可共用基础模型，来源和猜组须披露。
- [三项模拟测试](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/test_followup.log)核活动批次不得启动、已交接不得再领、调用失败保留状态。本机只核了 CLI 版本、登录状态、沙箱与评审脚本导入。真实评审能否完成仍取决于届时的本机会话、可用额度与评审独立性。禁止重复调度。若制卷或接续失败，先查同一预检目录的 `terminal-only.log`、`review-watch.log`、`chair-started.json`、`chair-exit.json` 和评审根的 `blocked.md`，只补核未完成的离线环节，保留已有原票。
- 完成以评审根的两份主表与两份附页原票、`alignment.json`、`audit.json`、`decisions.json`、`pilot.json` 与 `final-report.md` 为依据。尚未产出时不能引用预期数值。核实后再同步项目状态与后续正式研究条件。
