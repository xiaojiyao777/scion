# P6 跨条件配对诊断的执行器验收与启动

2026-12-27 北京时间 · [准备原件与分配](v05-p6-transfer-pilot-preparation-20261226.md) · [研究与分析设计](../../../experiments/v0.5/p6_transfer_pilot/design.md) · [预算与停批](../../../experiments/v0.5/p6_transfer_pilot/limits/design.md) · [执行与查询](../../../experiments/v0.5/p6_transfer_live/README.md)

## 启动前验收

按本轮授权接续已有 12 月 26 日目录。研究运行版 `bb51440c`，分配与核对 `90b68b9c`，专用执行器 `7b8787d2`。不改原始数据、展示顺序、模型、CLI、权限或决策。运行期间的记录与准备快照分存。

- [综合回归](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/live-tests-01.log) 284 项通过。覆盖真实子进程停批、代理返回和计量替身、进程管理器自身被杀、另开会话并忽略 TERM 的子孙，以及无关进程仍存活。进程退出后才进入核算。磁盘余量持续不可读也会停批，能写时保留余量未知和分配明细。
- 保留两次测试失败。[首次串行测试](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/live-serial-01.log)把原生落盘缺件误期望成后继导入失败。按原规则区分结算时索引已缺和结算后导入前失去原件。[新增捕获故障用例](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/live-serial-03.log)在 CLI 建目录前已触发停止，断言却要求目录存在。将故障注入点移至实际子孙启动后。真实执行仍以派发证据计费，无法排除已启动时按全槽留上界。
- [第一次运行演练](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/carrier01/operator/execution/batch-terminal.json)期间管理器和测试脚本有修改，4 槽结案、8 槽未运行，按源码变化停止。另开全新演练目录，使用最终执行器和实际 CLI，以虚拟探针和单轮脚本结案走完 [12 个位置](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/carrier02/operator/execution/batch-terminal.json)。[独立工具核回](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/carrier02-audit.log)全表，无缺件。两次真实模型消耗均为零。模拟用量不进入本批。
- [留存回放](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/readback-live.log)另核旧演练的十二项自然结案路径和两项正式筛选路径。配送 44 次隔离执行对应候选 105 个文件，装载 32 次对应 407 个。原生工作区可能在拒绝后删除。运行期间首次发现候选隔离请求就向私有目录复制，核回请求工作区、文件和副本。若在观察前已删除，保留可得证据并停批。副本不回填 P4，不供研究者导入。V5–V8 局部拒绝产生的求解与最终送筛区分核算。

## 实际启动

[批次起点](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226/operator/execution/start.json)为北京时间 **00:02:48**，控制器 PID 464845，tmux 会话 `scion-v05-p6-transfer-pilot-20261226`。起始可用 14.897 GiB、29,655,158 个 inode。全批以单调时钟共享 43,200 秒，对应最晚约 12:02:48 停派，另记清理时间。单槽 3,600 秒、144 次派发、最多一次正式筛选。启动、逐槽和运行中余量线仍为 14、9.5 和 8 GiB，均要求至少 10 万个可用 inode。启动时没有替换前序、清理材料或重建分配。

[路由](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226/operator/execution/route.json)模型列表 HTTP 200，空请求按预期返回 HTTP 400 与 invalid_request。唯一的[生成探针](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226/operator/execution/health.json)成功返回，HTTP 200，耗时 4.24 秒，输入 62、输出 18。模型为 gpt-6.2-sol / high，响应模型名相符，后端修订仍未知。全批研究上限 1,728 次，计探针最多 1,729 次。没有重试或备用模型。

[00:03:26 启动复核](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/startup-check.json)时，第 01 槽在跑配送前序。实际进程参数、运行目录、最小环境与原表一致，执行器脚本与私有留存逐字节一致。已发布 4 条 H 请求轨迹，均成功且 attempt_index 为 0。可用磁盘 14.89 GiB。尚无槽结算。文件数仅说明当时可见的请求，后续以逐槽派发账、全表和终态为准。

## 判读边界

四个自然前序和八个新条件后继全部保留。未经核对不得续跑或补位。终态后先复核处置、两侧原件、可见材料、实测和费用缺口。再按[两阶段双评](../../../experiments/v0.5/p6_loop_live/rubric.md)独立核实，区分本槽和外部继承、印证、主动区分与本人因反证改判后已执行的新行动。只有八个后继判跨条件处置，外部继承分母为四个有库位置。审计副本或评测侧复测不能充当研究者当时收到的内容。

本批是机制诊断。正式 E3 两项仍 `incomplete`。不产生 P7 提名或独立确认。研究侧正式原件同一账户可写，逐次套件挂载与全程访问证据不足，I9e 仍 `unverified`。E4 与 CVRP 原 B0 目标仍待证。
