# 24 槽公开 pilot 的磁盘准入与证据留存

2026-12-28 北京时间。范围限 [24 槽固定顺序](../p6_decision_offline/README.md) 的串行公开 pilot。**本批在线保留全部运行原件和源码副本**。不在槽间压缩，不从旧批释放空间，不同时安排正式大样本或 P7。公开材料的 **20 GiB** 是八个诊断 B/C 槽各 0.5 GiB 和八个开放 B/C 槽各 2 GiB 的计费上限之和。A 槽公开额度为零。每次只准入一个槽，已写材料始终占盘。并无预分配的 20 GiB，若实际用量接近累计上限，必须提前停批。

## 原件、回读与双评

研究根为 `/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228`。保留冻结的源码、输入、问题、计划、控制脚本和私有参考。密钥不写入归档。

- `runs/slot-NN` 原地保留轨迹、会话、公开研究、实际测试源码、候选与冠军、指标、终态、每次隔离执行的输入副本、请求与结果。对清理前捕获由运行时负责的材料保留原路径及其投影，避免改变后续 attempt 能读到的内容。
- [运行侧留存](evidence.py)在正式执行时抓取候选工作区到 `operator/observed-workspaces`，使原生清理后的候选仍能核对。槽后另向 `operator/source-retention` 复制仍在的 candidate_workspaces、champions、workspaces 源码树，核对副本、实际正式输入、源码清单与结果。保留 `operator/execution` 的调度、日志、失败、留存核对和未运行行。两处运行侧副本都不向研究 agent 投递。
- [独立双评](review.md)共用同卷、研究根之外的[一份只读脱标签包](review_packet.py)，独立填初评和附评，映射仅限评审组织者。保留 1.5 GiB，覆盖历史高压约 0.971 GiB 后尚余约 542 MiB 供目录、映射、表单、评审和复核。导出时逐槽检查，包及映射按实际分配块复核。若容量或脱标签核对不足，暂停交卷，保留原件，不截断材料或先交部分槽。两份评审分别保存，继续保护主机余量。
- 本批仅有同卷证据留存，未作独立容灾备份，不能抵御整卷损坏，也不能据此认定 P7 独立保管通过。旧批压缩件和未运行记录沿用各自[终态](../p6_segment/terminal.md)及[冷存清单](../p6_renewal/cold.md)。

## 准入与故障处置

[storage.check](storage.py) 只读已建立的输出根，在实际文件系统上取当前用户可用字节和 inode。根、临时目录、运行及操作目录和已存在的槽目录须同卷、可写、可进入，无符号链接。允许尚未创建的槽目录。矩阵、路径归属和初次运行由 [inputs.py](inputs.py) 与 [carrier.py](carrier.py) 另核。

|检查点|可用空间下限|用途|
|---|---:|---|
|冻结后、路由与探针前及执行期间的 preflight|9.75 GiB|按最重槽 7 GiB 加先前落盘 2.75 GiB|
|每槽 before|A 5 GiB，诊断 B/C 5.5 GiB，开放 B/C 7 GiB|3 GiB 主机与收尾，1.5 GiB 双评，0.5 GiB 当前槽私有写入，再加该槽全部公开额度|
|进程存活期间 running、留存后 after、交卷前 review|4.5 GiB|守住主机与双评余量|
|交卷期间和包完成时 reviewing|3 GiB|双评开始使用预留空间，守住主机余量|

每次还须余 200,000 个 inode。距离任一门槛不足 256 MiB 或 50,000 个 inode 标记预警，未跌破时允许继续。空间、inode、读数或输出路径异常分别报 `storage_floor`、`storage_inode_floor`、`storage_unavailable`。运行控制器停止派发，进行中的命令沿原监督器回收，尽力保存原生处置、未完成证据和其余未运行位。留存失败沿 `retention_failure` 停批，不覆盖原始结论。不能用删日志、搬树、换样本、追加额度或自动重试越过保护线。轮询无法保证在突发写满或卷故障时写出完整终态，缺项保持未知。

## 怎样核算 9.75 GiB

[同卷演练](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/guards.json)于 07:59:36 记录可用 10,910,597,120 B 即 10.161 GiB，剩余 29,424,367 个 inode。用离线矩阵在预检目录采集 75 个检查点，含 24 槽前中后和双评，均通过。这些检查没有派发请求，未模拟真实增长。启动还须在实际输入和控制脚本落盘后重查。

[历史分层测算](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/measure.json)沿用两题 × 诊断或开放 × 三臂共 12 格，每格取两槽。按格中均值或最大值代入，两类口径互相校准，不相加。单位为 GiB。

|历史依据|24 槽均值情景|逐格高压|盲包均值|盲包高压|
|---|---:|---:|---:|---:|
|[两段 300 槽](../p6_segment/terminal.md)，每格 25 槽，原生存储账|0.864|1.196|0.642|0.965|
|[事故前 195 槽](../p6_renewal/capacity.md)，每格 16–17 槽，完整展开分配块含二次树和日志|1.548|2.061|0.649|0.971|

前者核对轨迹计数和终态投影，公开账仅占其中约 0.245 / 0.324 GiB。后者包含文件系统开销，作为逐槽高压回放的基础。另计下列新增写入。

1. [近期六个实际首筛](../p6_falsification_review/terminal.md)的 `--isolate-formal` 留存中，CVRP 88 份共 1,998,848 B，Warehouse 128 份共 7,503,872 B。每次在实际文件分配块之外，目录、请求、源码清单和结果等最高合计 16 KiB。[测算](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/isolation.json)按协议各阶段选较大的实例文件、双侧和全部种子计，另给每槽 96 份额外检查副本的压力情景。四阶段示例中，配送取首筛、扩筛、验证、冻结，装载取首筛、验证、扩验、冻结，24 槽新增 0.572 GiB。若四次都按最重阶段计则新增 0.756 GiB。这是容量敏感性测算，未改变真实协议。
2. 同批抓取单棵候选的分配量最高为 872,448 / 11,898,880 B，另按 1、4 或 12 棵每槽叠加到历史完整展开量。[逐槽回放](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/replay.json)按原序累加已完成的高压槽，再加下一个槽的 before 门槛。各情景的最高点均在第 20 槽准入前。

|每槽抓取数|隔离执行情景|24 槽全部落盘估计|最高准入所需起始空间|
|---:|---|---:|---:|
|1|四阶段示例|2.775 GiB|8.962 GiB|
|4|四阶段示例|3.203 GiB|9.224 GiB|
|4|每次取最重|3.388 GiB|9.345 GiB|
|12|每次取最重|4.530 GiB|10.044 GiB|

按四棵、最重阶段测得第 20 槽前累计 2.345 GiB，按 2.75 GiB 预留。十二棵极端情景已超过该预留。模型新增的重复回读、测试树、异常输出和其他研究也能改变盘面，故逐槽检查优先，首检通过不保证全批完成。

## 离线压缩与故障演练

只用[上一轮离线 CLI](../p6_decision_offline/README.md)的两组三臂脚本样例，向独立预检目录写入 tar.zst，逐卷对照旧件。10,249 个目录和文件原占 181,149,696 B，卷占 9,265,152 B。整组还原试验另留 10 GiB 后空间不足，首轮未解包，随后[仅完成配送组](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/restoration.log)。改为[逐槽独立解包复核](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/restore-slots.log)，六槽路径、类型、权限和全部文件内容一致，最大单槽临时增加 73,629,696 B。仅清理自建临时解包目录。没有把这个压缩率计入准入，也没有对真实批开放冷存。若后续要冷存，须在原件仍可读时另核对卷、独立解包和评审回读所需空间。

[19 项合成测试](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/storage/test02.log)覆盖字节与 inode 边界、预警、错误额度、已有根与未来槽、链接、跨卷、拒写和读数异常。可在仓库根复核。

```bash
PYTHONPATH=scion/experiments/v0.5:scion:. /home/clawd/miniconda3/envs/claw/bin/python \
  -B -m pytest -q -p no:cacheprovider scion/experiments/v0.5/p6_decision_pilot/test_storage.py
```
