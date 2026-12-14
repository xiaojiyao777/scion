# P6 新批的磁盘与模型供给测算

2026-12-14 北京时间。此页只记录离线验证。[分配](allocation.md)沿用 300 槽，四个问题与任务层各 25 个三联组。测算没有调用模型、求解器或修改历史档案。

**同卷可以按组冷存三类源码树。** 新批源码、正式输入和计划落盘后，22:00:07 的[测量与回放](/home/clawd/research/scion-experiments/v05-p6-renewal-readiness-20261214/final.json)记录可用 39,723,827,200 字节，即 36.996 GiB，剩余 inode 30,786,714。按冷存占原分配块 10% 的高压情景，首槽前需 **39,213,492,148 字节**，约 36.5204 GiB，余 0.475 GiB。现有卷也承载其他研究，启动前须重采样。第一组三槽自身只需 22 GiB，不能凭它推断整批可完成。若保留全量展开件，按同一高压情景尚缺约 15.56 GiB。

## 怎样复算

按[12 月 8 日批次的留存及故障记录](../../../docs/experiments/v0.5/v05-p6-replication-postrun-20261212.md)选取代理事故前 195 个已结算槽，含 17 个局部调用耗尽。其后 27 个受故障影响的槽和 78 个未运行槽在旧批中保留。预测不借用故障重复请求的异常压缩率。

[分配块记录](/home/clawd/research/scion-experiments/v05-p6-renewal-readiness-20261214/inventory.json)按两个终态批的计划目录统计。复原新增运行的代价时，加回[历史二次副本原分配量](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/copy-allocations-before.json)和逐槽记录，扣减冷存对象时只认定[实际公开原树](/home/clawd/research/scion-experiments/v05-p6-renewal-readiness-20261214/tree-sizes.json)、候选和冠军子目录，以及二次副本树。父目录、capture.json、source.json 和投影保持展开。按历史顺序重算得 43.7349 / 51.9144 GiB，与[历史回放](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/storage-replay.json)的均值与高压相符。

以下均用[本批实际顺序](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/run-plan.json)。对每个历史槽先计算其冷存后体积，再在每格 16–17 个观测中取均值或最大值。各项最大值允许来自不同槽。总原始新增分配量为 19.347 / 25.760 GiB，盲包预留为 8.112 / 12.137 GiB。下表列出完整过程所需的起始可用量，含运行中保留额度。单位均为 GiB。

|新批留存方式|均值情景|高压情景|高压下对本次空间的结余|
|---|---:|---:|---:|
|完整展开|44.265|52.553|−15.558|
|仅二次源码副本压到 10%|38.568|46.031|−9.035|
|二次源码副本 10%，轨迹与会话索引 20%|36.661|42.217|−5.222|
|二次副本、冠军与候选树 10%|33.583|39.689|−2.693|
|再含公开保留树，三类均 10%|30.901|36.520|+0.475|

按[原保护线](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/deployment.json)，每次检查需保留 8 GiB 主机与收尾、10 GiB 双评与 P7、累计盲包估算中超出 10 GiB 的部分，以及 20 万个 inode。每组三槽前另加本组三个公开额度和每槽 1 GiB 私有余量，共计诊断 4 或开放 7 GiB。第二、三槽另查自身余量。名义公开额度合计 250 GiB，运行中按组准入。本批均值与高压的最高准入点都在第 298 槽。

## 三类树的流式抽样

仅取 12 月 8 日批前 12 槽，每格一槽。用 [cold.py](cold.py) 的目标、目录遍历、紧凑清单与逐槽 tar 流，zstd 级别 3，单核、单线程、nice 19、空闲 I/O，压缩流仅交给 wc 计数。第 1–6 槽的 20 份已冷存二次树按[原相等核对清单](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/source-copy-inventory.json)映射原树，并使用二次路径写入流。第 7–12 槽直接读取已有副本。各槽分配块数均与历史值相同。没有落压缩卷或改变旧件。

[抽样脚本](/home/clawd/research/scion-experiments/v05-p6-renewal-readiness-20261214/sample-ratios.py)和[逐格结果](/home/clawd/research/scion-experiments/v05-p6-renewal-readiness-20261214/ratios.json)记录原分配量 591,642,624 B、压缩流 29,153,815 B、等长清单 5,354,254 B。卷与清单分别向上取整至 4 KiB，另加每槽 8 KiB 杂项后共 34,652,160 B，合计 **5.86%**。

|原格|A|B|C|
|---|---:|---:|---:|
|CVRP 诊断|8.50%|5.80%|6.99%|
|CVRP 开放|7.87%|5.98%|6.70%|
|Warehouse 诊断|5.74%|5.73%|5.72%|
|Warehouse 开放|5.64%|5.81%|5.77%|

10% 超过此次每个样例的实测占比，仍可能被新生成树、额外记录或其他写入突破。若实际占比为 8%、12%、15%，高压所需依次为 36.169、36.872、37.400 GiB。运行中按已提交卷、清单与实测可用空间核查。存储或校验失败沿正式停止规则保留未完成证据和未运行行，不临时删减留存。

## 写入与恢复峰值

- 新批第 4–6、10–12 槽为 P7 预选，全程展开。其余三联组只在下一组首次准入前冷存上一组，故第 298–300 槽也按完整展开计入收尾，保留所有轨迹、会话索引、投影、正式输入、终态与引用。父目录和三类树以外的原件不动。压缩卷独立解包比对通过前，原件仍在。
- 高压 10% 时，整组原件、冷存卷与整组独立解包同在的峰值连保护线为 30.187 GiB。写卷前还检查两倍单槽解包预算。样本中该预算最大为分配量的 2.41 倍以内。按三倍分配量另加 2 MiB 每槽模拟预算，加上前述空间中的原件、卷与保护线，峰值 30.791 GiB。真实预算由逐文件字节与目录数核算。
- 三类冷存后长期占用高压 9.727 GiB。[原生盲评导出器](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/formal-review-packet.py)要完整读取 public_research。先按槽将公开 tree 还原到原路径，核对清单及完整证据范围。恢复共约 3.522 GiB，连盲包及主机预留需 33.385 GiB，另计单槽恢复检查为 33.587 GiB。盲包和 P7 落地前仍按实量分别复核。全部冠军、候选和公开原树与盲包同时展开会到 40.543 GiB，完整原始审计须另核空间或按需分组还原。
- 已结算的两次正式研究中，现有 campaigns 共 14.46 GiB。排除 P7 和初评直接引用，轨迹与会话索引至多 2.84 GiB、冠军候选等树 5.82 GiB、公开保留源目录 3.25 GiB、其余公开研究材料约 1.13 GiB。数值是目录分配上限，未扣除压缩卷开销。两批在线二次副本目录合计约 0.65 GiB。已有异常卷、盲评卷和二次副本卷没有再计释放量。当前 ext4 卷没有原路径透明压缩。此次容量方案完全不依赖改动旧批。

## 供给窗口

22:00 的本地端口在监听。既有 [H/C 四槽终态](/home/clawd/research/scion-experiments/v05-p6-handoff-sol62-20261214/operator/execution/batch-terminal.json)与[汇总](/home/clawd/research/scion-experiments/v05-p6-handoff-sol62-20261214/private/outcomes.json)记录 219 次调用、10,833,451 输入、75,933 输出 token，各槽无已记录 provider 错误。另有该批 20:19 的一次成功探针和[另一独立研究 21:53 的成功探针](/home/clawd/research/scion-experiments/v05-p6-choice-sol62-20261214/operator/execution/health.json)。模型均为 `gpt-6.2-sol`。这些记录只覆盖相应时点，不能核实多日连续供给、余额或重置安排。

|新批场景|物理调用|外层累计时长|输入 token|输出 token|
|---|---:|---:|---:|---:|
|各格均值|9,990|86.84 小时|299,283,132|6,748,092|
|各格最高|17,200|115.66 小时|646,478,725|12,008,700|
|原总上限|36,000|375 小时|未设此项|未设此项|

调用与时长使用全部 195 槽，token 仅按 190 个已知槽分格估算，其余 5 槽仍未知。时长不含外部排队或维护。调用与外层预算按原槽限制，用量推算不改变准入、重试与终止规则。正式批前单独的一次探针不替代持续供给证明。共享故障按[运行手册](../../../docs/operations/experiment-runbook.zh.md)停止，避免对同一故障跨槽反复请求。

## 本地复核

使用当前主机既有统计快照。默认脚本只重算与采样，不发请求、不写入档案。初次采集选项 `--inventory` 使用独占新文件，本轮已有底账。

```bash
D=scion/experiments/v0.5/p6_renewal
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B "$D/capacity.py"
"$PY" -B -m pytest -p no:cacheprovider -q "$D/test_capacity.py"
```

七项合成测试覆盖动态保护线、组内不提前释放、P7 全留、盲包还原范围、逐槽压后再分格、缺失用量与抽样不全的处理。
