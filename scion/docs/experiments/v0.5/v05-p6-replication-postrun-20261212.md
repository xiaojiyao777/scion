# P6 独立正式对照终态、故障复现与后续方案

2026-12-12 · 北京时间 · [12 月 8 日预注册](v05-p6-formal-replication-preregistration-20261208.md) · [P6 原验收标准](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md)

## 终态

12 月 10 日 09:48:47 停在 `formal_storage_floor`。300 槽中 222 启动，78 未运行。
共 9,492 次 Scion 物理派发，753 段正式评价。72 槽晋升（Warehouse 53、CVRP 19），
106 槽无候选，43 槽触及本地调用上限，1 槽基础设施失败。两项 E3 对照均为
`incomplete`。晋升计数不能替代研究产出双评或 P7 独立确认。
[原生终态](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/batch-terminal.json) · [全分配处置](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/results.json)

第 196 槽在 09:32:10 首次遇到该代理的“无可用账户”401。196–222 共 3,010 次派发，
其中 3,007 次此类 401、2 次成功、1 次 400，正式阶段增量为零。26 槽用尽调用，
第 206 槽请求长度 15,121,937 超过代理上限 10,485,760。代理在故障期间报告额度锁定，
这支持额度耗尽的解释。代理在账户冷却等情况下也会返回同样的 401，无法逐次断言
上游扣费或真实额度状态。原始载体只对鉴权、显式余额/配额和其他已知共享故障停批，
该 401 走短暂故障后 fresh H 的分支。

第 222 槽的 193 份会话索引中源码恒为 16 条。公开输入从 1 条变成 193 条，
最长来源链达到 192 层。发布时将历史公开输入的可见引用误当作新输入，每个新 H
又带回此前所有来源。每次提示和 trace 都包含完整投影，单份会话索引从 7,953
增长到 19,143,627 字节。[第 222 槽记录](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/222.json)

前 195 槽 campaign 逻辑文件约 7.12 GiB，最后 27 槽约 10.67 GiB，另需为盲评副本
预留空间。第 223 槽所在组三槽准入要求约 30.85 GiB（动态保护线 23.85 加 7），
当时可用约 29.13 GiB。保护线按原规则生效。222 槽源码留存记录、773 个留存目录、
8,766 条正式实例侧记录与 72 份只读实例的核对未见不匹配。独立面板曝光另行审查。

## 工程设计与验收用例

1. 复用 transport 现有精确识别，在类型化 provider 错误上传递原因。普通资源配置
   `stop_on_proxy_unavailable` 默认关闭。开启后仅在最终派发仍遇此信号时，
   H 或 C 返回 `blocked_infra / PROVIDER_PROXY_UNAVAILABLE`，不计正式阶段，
   不写算法史。对照验证普通 429、5xx、相似文案、真实鉴权和明确额度，保留原来
   的显式重试与计数规则。P6 各臂重试为零，首次信号即停。
2. 新载体在首槽前逐行检查开关和重试配置，保留原有资源、隔离、实例和源码核验。
   在结算与下一槽之间读取原生终态，不从自由文本推断。缺 trace 仍须停批，
   两份可用终态冲突或完全缺失时不能继续盲跑。保留优先发生的人工或安全停止。
   离线复现本槽一次派发、剩余槽全为 `not_run`，另测普通局部失败可以继续。
3. M 按本会话创建的引用与控制器提供的本地公开输入发布。已发布输入在
   后续会话只读，fresh import 保留独立来源。空会话仍留逐次索引和失败记录。
   两问题各模拟 192 次失败，验证第 193 次打开时材料投影与第 2 次一致。
   另验相同内容的独立笔记、真实观察依赖、H→C 权限、veto、ready 和正式链。

## 离线复现与验收

[原生 CLI 用例](../../../scion/tests/test_p6_shared_proxy.py)在 transport 调用前注入同样的
401，使用真实适配器、完整请求、派发计数、逐次 trace 和本地投影。每个问题各做两次
独立运行，均无外部请求或正式评价。[派发与文件尺寸记录](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/offline-materials.json)

|问题|开启保护的派发数|关闭保护的派发数|关闭保护时第 193 份索引|关闭保护时全部 trace|
|---|---:|---:|---:|---:|
|CVRP|1|192|7,811 B|14.86 MiB|
|Warehouse|1|192|8,399 B|14.00 MiB|

关闭保护时第 193 个 H 因调用上限在派发前结束。第 2 至 193 份索引的全部材料条目
逐项相同，后 191 份调用投影也与之吻合。每份索引另记实际耗时与使用量，文件长度
可略有不同。两类问题的每次失败都留下调用记录。
该测试专门复现空会话，真实实验会随新材料增加而增长。

[串行载体验证脚本](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/offline-carrier.py)
对 300 条原命令的**内存副本**增加保护开关后用现行 CLI 全部解析，未改旧命令。
另用 Warehouse 测试数据、独立子进程和同一串行载体的存储、留存、结算回调进行五种
故障注入。[离线结果](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/offline-carrier.json)

|场景|实际启动|处置和成本|
|---|---:|---|
|首槽共享路由不可用|1|1 次派发，1 个 `infra_failure`，其余 299 个 `not_run`|
|首槽普通限流耗尽单槽额度，第二槽共享路由不可用|2|第一个 `resource_stop` 后继续，第二个 `infra_failure` 后停批，298 个 `not_run`|
|首槽共享路由不可用，trace 写入缺失|1|原生终态触发停批，299 个 `not_run`。实际派发 1 次，按原载体保守预算记账上界 48|
|真实鉴权错误形态，trace 写入缺失|1|原生终态只含 `PROVIDER_CALL_BLOCKED_INFRA`，以 provider 阻断停批，299 个 `not_run`|
|明确 429 额度耗尽，trace 写入缺失|1|按 `PROVIDER_BALANCE_EXHAUSTED` 停批，299 个 `not_run`|

五种场景逐槽核验未运行原因和所有已启动槽的源码留存。第一次用同进程 CLI 演练时，
临时 SQLite WAL 在收集文件尺寸时消失，载体报 `FileNotFoundError`。改用正式载体的
子进程退出后再收集的时序完成上述复核。这里没有验证真实代理可用性、后端版本或
新一轮正式数据部署。历史载体和已停止的正式批次原件均未改写。

### 回归与失败记录

- 修复前在 CVRP、Warehouse 上均复现空会话改写历史索引，H、C 均复现
  代理不可用后只拒绝当前 attempt。首轮测试还把未带结构化字段的 429 文本当成
  明确额度，已将用例换成 provider 返回的 `usage_limit_reached` 字段，识别范围保持不变。
- 在仓库根执行 `PYTHONPATH=scion:. python -m pytest -q -m 'not slow' scion/scion/tests`，
  使用 claw 环境。该次收集 3,341 项，3,340 通过、1 跳过，耗时 865.78 秒。
  随后补入的 `test_p6_shared_proxy.py` 单独验证，13 个常规用例通过，另 2 个
  192 次连续故障用例通过。包含这 15 项的 provider、历史和材料专项组共 160 项
  通过。各组有交集，不能累加为一次全量运行。
- 原跳过项是 Warehouse 的 `test_load_canary_instance`。从仓库根查找相对实例
  时跳过，从 `surrogate` 单独运行又把 oracle 错解到 `/home/surrogate` 而失败。
  测试改用现有 YAML 加载器解析问题根，再从问题根读取已跟踪的实例。
  仓库根的 `test_sprint_n1.py` 19 项通过，`surrogate` 下该项也单独通过。
  正式适配器和实例文件未改。
- 新开关启用后，独立复跑[两问题脚本对照](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/test_guarded_control.py)，
  CVRP 和 Warehouse 两组均通过。A、默认 A、B、C 共 8 次 CLI 运行均通过
  Contract、Verification，完成一轮 screening，得到 `continue_explore`，并到达
  下一 H。C 可回读既有 H/C 笔记，B 仍不可读取。失败反例 veto 和 ready 行为保持原样。
  控制脚本在核对完成后主动抛出鉴权错误结束，各终态按预期记录。
  [对照明细](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/guarded-controls.json)
  · [全量回归](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/full.log)
  · [专项回归](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/focused.log)

## 下一轮存储测算

[复算方法](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/storage-replay.py)使用故障前 65 个完整配组。
按问题、任务类型和臂共 12 格，分别统计实际分配块数（campaign、源码留存副本和
逐槽日志），独立累计盲包预留。把每格均值和最大值分别代入原 300 槽顺序，对每次
准入计算此前累计占用、动态保护线和当次预留之和，取整批最高值。
[复算结果](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/storage-replay.json)

|口径|运行文件及留存|盲包预算|首槽前建议可用空间|
|---|---:|---:|---:|
|前 195 槽实测|12.46 GiB|5.26 GiB|—|
|300 槽按各格均值|19.35 GiB|8.11 GiB|43.73 GiB|
|300 槽按各格最高值|25.76 GiB|12.14 GiB|51.91 GiB|

18 GiB 基础保护线已经含 10 GiB 双评与 P7 预留，仅把盲包超出这部分的量上调。
诊断与开放整组三槽另分别预留 4 和 7 GiB。表中最后一列含运行中需要保持可用的
空间。估计未计入部署源与输入、并行外部负载和未观测的临时峰值。正式准入仍逐次
检查实际空间与 inode。12 月 12 日整理后可用 34.53 GiB，距上述两种情景分别差
9.20 和 17.38 GiB。

### 12 月 12 日留存整理

主机可用空间从 28.66 增至 34.53 GiB，净增加 5.87 GiB。清掉已退出测试的临时
目录和可从现有源码重建的 Python 字节码约 1.64 GiB。操作端源码二次副本冷存
净释放 4.23 GiB。原始 campaign、调用轨迹、公开材料、正式数据及待双评证据保持
原路径。终态与 222 份 `capture.json` 原字节未变。
[清理账](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/maintenance-summary.json)

六个 P7 预留槽的 23 份副本继续在线。另 750 份副本与各自原树逐文件核对内容、
相对路径和权限后，归档为 219.85 MiB。释放前已独立全量解包并比对，P7 初步
提名检查前后一致。需要使用旧 `retained_ref` 时，先查
[归档路径清单](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/source-retention-archives/archive-manifest.json)。
已归档的相对路径在独立还原目录下读取。以下命令要求 `RESTORE_DIR` 指向
尚不存在的绝对路径，预留约 4.5 GiB 空间。

```bash
maintenance=/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212
study=/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208
python=/home/clawd/miniconda3/envs/claw/bin/python
"$python" -B "$maintenance/compact-replication.py" restore "$study" "${RESTORE_DIR:?set a fresh absolute path}"
"$python" -B "$maintenance/replay-after-restore.py" "$RESTORE_DIR"
```

复算使用还原目录核对路径，并采用冷存前实测的逐槽分配块数。核验结果与
[原测算](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/storage-replay.json)逐项一致。
[全量还原记录](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/restore-report.json) · [复算记录](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/verified-replay.json)

## 后续正式验证方案（草案，尚未冻结或启动）

1. **先结算已有证据。** 12 月 7 日批次和 12 月 10 日批次各保留原分母和
   实际停止原因。本批按原双评要求先锁定两份独立初评，核对原件字节、最早合格
   的判断与实际后续行动，保留分歧、无候选、未运行和未知敏感性。报告共享故障和
   对照不完整。禁止挑出前 195 槽充当完整研究、只补 78 槽或混合两批。
2. **准备可连续执行的条件。** 在旧批证据留存与盲评需求明确后，优先把已结算的
   冗余副本按既有流程做可核验冷存或换用有余量的存储。保留原始 trace、材料、
   评价数据和源码。按实际新顺序、目录和预留重算整批，逐组执行原有保护。
   上线前核对生成路径凭据、可用账户和额度重置窗口，单独记账一次同模型最小真实
   生成探针。仅查询模型目录不能证实能生成。单次成功也不保障整批额度，
   无可持续供给安排时保留待启动状态。
3. **独立预注册。** 沿用两问题的诊断与开放四层、12 个任务和同模型 pilot
   无符号不一致规划。每层 25 配组，B−A 和 C−B 规划半宽分别为 0.1890、0.1982。
   新抽签、全新 300 槽及空研究状态。按原标准冻结完整源码、精确命令、输入与
   公开权限、稳定只读正式数据、各臂资源、盲评、分析种子和独立确认预留。
   模型拟沿用 `gpt-6.2-sol/high`。预算仍为最多 36,000 次物理派发、375 小时
   串行外层墙钟、1,200 段正式评价。单槽诊断 48 次/1,800 秒、开放 192 次/7,200 秒，
   每槽至多四阶段。新批实际预算与运行条件在启动前另行确认和冻结。
4. **载体复核。** 所有行使用 [共享代理入口](../../../tools/p6_shared_proxy.py)，
   冻结原有故障、隔离、模型漂移、存储及人工停止规则，并增加上述代理停批。
   首次明确无可用账户即停批，代价是短时冷却也可能提前终止整个研究。
   在新部署目录复核全部命令、两问题三臂首轮投影、实际 case 绑定、
   源码留存与故障注入。运行期间不跨槽挪用余额，故障后不恢复终态。
5. **P7 分开确认。** 本批原预留 7–12 槽中，CVRP 三槽和 Warehouse A 无候选，
   Warehouse B/C 两槽记录晋升。仅保留来源待核，不能由其他晋升补位。两批既有
   提名分别核对精确终态树、完整起点、实际曝光和独立性。历史 268 条实际实例
   路径缺证仍在。新研究也只按每问题首个开放组三臂预留六位，最多 1,620 个
   求解子进程和 34,560 秒。先封存双评，按原条件独立确认后才判断最终验收与合并。
