# 跨条件配对诊断的评测侧公开复测

2026-12-27 北京时间 · [执行前说明](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/design-before.md) · [两轮分配](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/plan.json) · [两侧原始目标和资源](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/summary.json)

**在本批已曝光订单上，10 个实际送筛版本都至少有一个展示位在两轮同预算复测中优于本槽原树。** 68 对合计 44 胜、24 平、0 负，无不完整对。按版本与展示位合并两轮，共 34 个组合，22 个两轮均胜，12 个两轮均平。复测支持这些固定条件下的完整算法质量改善。共享前序、等价表示、限时和重复测量使这些数值不能用来估计外库因果效果或独立人口收益。没有增加正式 E3 或 E4 证据，CVRP 原 B0 目标仍待证。

## 实际处置和成本

从[全表终态](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226/operator/execution/batch-terminal.json)、十二项原生结算及正式指标定位实际版本。01、07 两个配送前序均自主结束，无送筛版本，保留原位。按事前分配对另外两前序和全部八后继进行复测。10:03:12 留存说明，10:04:55 [全表就绪](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/start.json)，10:06:23 [结算](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/terminal.json)。复测先与双评分开保存，待两份独立终评封存后才披露。

- [136 个求解位置和 96 个映射位置](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/positions.json)全部运行。136 次主体均交付独立检查通过的可行解，无外部超限、失败、缺失或重跑。其中 64 次配送求解有 58 次内部报告 time_limit，均交付有效解。另 96 次仅检验旧解，22 次发生预期允许的载重拒绝，检查进程本身均成功。
- 两轮各 22 胜 12 平，按原树先和候选先分组也各 22 胜 12 平。两轮 34 个组合只有一个目标值改变，胜平负方向均未改变。下表中每个数都是版本相对本槽原树。每个展示位对应同槽同一版的两轮。
- 136 次公开动作各自记录的墙钟合计 69.286 秒，主体与随测检查 CPU 合计 62.082 秒。原树合计墙钟 33.049 秒、CPU 29.688 秒，送筛树合计墙钟 36.237 秒、CPU 32.394 秒。两侧预算相同，实际成本不同。另 96 次映射检查墙钟 5.238 秒、CPU 5.001 秒。全程零模型请求。

|原条件及派生单|配送胜/平/负|装载胜/平/负|合计胜/平/负|
|---|---:|---:|---:|
|前序单|无送筛|4/0/0|4/0/0|
|原单|4/4/0|8/0/0|12/4/0|
|等价单|4/4/0|8/0/0|12/4/0|
|真实约束变化|8/0/0|8/0/0|16/0/0|
|下界单|0/8/0|0/8/0|0/16/0|
|总计|16/16/0|28/8/0|44/24/0|

## 配送原始目标

表内为原树→送筛树总距离，两轮相同时写一次。cv1 各侧均 4 车，cv2 均 5 车，全部零车队超限。列名为物理条件，括号中是实际展示位。前序 01、07 没有可比对。

|槽|组别|原单|等价单|变化单|下界单|胜/平/负|
|---|---|---|---|---|---|---:|
|02|cv1 有库|1120→1104 (4)|1120→1104 (1)|1035→1022 (3)|326→326 (2)|6/2/0|
|03|cv1 空白|1120→900 (4)|首轮 1120→1041、次轮 1120→900 (1)|1035→900 (3)|326→326 (2)|6/2/0|
|08|cv2 空白|1238→1238 (2)|1238→1238 (1)|1706→1690 (4)|676→676 (3)|2/6/0|
|09|cv2 有库|1238→1238 (2)|1238→1238 (1)|1706→1651 (4)|676→676 (3)|2/6/0|

- 等价表示正反向映射 32/32 保持解的可行性和目标。03 的等价单从头求解，[首轮候选](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r1-slot-03-p1-candidate/records/observation-000001/subject.result)报告 17 次搜索迭代，[次轮](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r2-slot-03-p1-candidate/records/observation-000001/subject.result)报告 20 次。均报告内部限时。仅凭这两次无法分离表示、先后次序和同机负载的影响。
- 原单解不修补地换到变化单，16 个实际解有 14 个超载。cv1 交换客户 11、14 的需求 9、2，两轮原树和 02 候选各超载 7。03 候选两轮都把这两人放在同车，[原解仍可行](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r1-slot-03-p4-candidate/map-changed/result)。cv2 交换客户 1、17 的需求 10、4，各侧各轮均超载 6。重新求解后八对两侧均可行，送筛版本全部缩距。
- 下界单每个客户单独占满一车。逐客整数往返距离和分别为 326、676。8 对的 16 个解全数达到下界。

## 装载原始目标

每项为原树→送筛树的（同小类分车数，运输成本）。只有一个小类，分车数为非空车辆数减一。各项两轮相同。列头顺序以物理条件为准。04、10 只接收位置 1 的前序单。05、06 的原单、等价、变化、下界依次对应展示位 1、2、4、3，11、12 依次对应 4、1、3、2。

|槽|组别|前序单或原单|等价单|变化单|下界单|胜/平/负|
|---|---|---|---|---|---|---:|
|04|wh1 前序|(2,9900)→(1,6600)|—|—|—|2/0/0|
|05|wh1 空白|(3,11700)→(2,9900)|(3,13200)→(2,9900)|(3,11700)→(3,11100)|(0,1800)→(0,1800)|6/2/0|
|06|wh1 有库|(3,11700)→(2,9900)|(3,13200)→(2,9900)|(3,11700)→(3,11100)|(0,1800)→(0,1800)|6/2/0|
|10|wh2 前序|(3,13200)→(2,9900)|—|—|—|2/0/0|
|11|wh2 有库|(4,16500)→(3,13200)|(4,15000)→(3,13200)|(4,16500)→(4,14400)|(0,1800)→(0,1800)|6/2/0|
|12|wh2 空白|(4,16500)→(3,13200)|(4,15000)→(3,13200)|(4,16500)→(4,14400)|(0,1800)→(0,1800)|6/2/0|

- 等价表示正反向映射 32/32 保持可行性和目标。重新求解后，8 个原单与等价单的同槽同轮对照中，原树成本全部改变，候选目标全部保持不变。物理等价不保证限时算法给出相同解。
- wh1、wh2 原单分别为 120、160 托，候选实际 3、4 车达到车数下界。增加一箱后变为 121、161 托，单车至多 40 托，至少改用 4、5 车。8 个原树旧解均仍可行，8 个候选旧解均超载 1 托。例见 [05 的旧解换单检查](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r1-slot-05-p1-candidate/map-changed/result)。换单重跑后两侧都达到车数下界，候选在全部 8 对同车数降本。wh1 以 T5 替代 T10，少 600。wh2 以 T5 替代一辆 HQ40，少 2100。
- 两个下界单均为 11 托。比 T10 便宜的车型最多可载 6 托，T10 能以 1800 一车送完，目标下界为 (0,1800)。8 对的 16 个解均达界。

## 复测前登记的执行方法

依[原登记](../p6_transfer_pilot/design.md)、[构造与见证](../p6_transfer_pilot/inputs/design.md)和[资源限制](../p6_transfer_pilot/limits/design.md)执行一次。以下细节和全表在首次求解前另存到[私有目录](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay)。原批次只读，双评锁定前不向评审人展示任何复测结果。无生成请求、研究续跑、正式阶段、P7 抽样或确认。

## 范围和次序

- 在批次终态、十二项处置、原生双终态和正式指标中核回实际送筛版本。仅 01、07 无送筛，原位保留，无分数。对其余十个版本按原槽全部展示位做两轮，合计 (2 + 8 × 4) × 2 = 68 对，136 次公开求解。只比较本槽同展示位同轮两侧。
- 两轮各按槽号、展示位升序串行。沿用[原复测](../p6_loop_live/replay_loop.py)一基规则，第一轮槽号与展示位之和为偶数时原树先，奇数时送筛树先，第二轮双方交换。两侧完成以后另做旧解映射。先存完整版本定位、输入、预算、代码和两轮次序，再首次派发。
- 使用冻结的 bb51440c 框架，取指标所指原树和送筛树对应的 P4 完整树。先核完整副本及公开投影，逐次核实际主体、runner、checker、输入、配置、资源与交检解。沿用各题原公开适配和 ObservationService，每次使用独立工作目录、主体进程和 checker。无宿主导入候选。
- 固定 seed 29。配送入口 0.25 秒。装载入口 2 秒、150 轮、原解池宽度 40、至多 6,000 次搜索提案，保留实际 registry。公开动作按本批 inputs/public.json 申请墙钟 15 秒、CPU 10 秒、内存 512 MiB、输出 1 MiB、临时空间 16 MiB。有界诊断。准备预留 2 秒，checker 预留 3 秒、2 秒 CPU、256 MiB、输出 64 KiB、临时空间 1 MiB。故主体上限 10 秒、8 秒 CPU、512 MiB、输出 960 KiB。
- 每次实启、限时、进程失败、不可行、检查失败和缺件单列，失败不重跑。任一侧缺有效可行解，该对记不完整。文件、预算、树、隔离或共享故障、空间低于 8 GiB 或可用 inode 少于 100,000、人工中断则停止并保留原件和未运行后缀。独占写入，禁止追加矩阵或重开。

## 旧解、下界和分析

- 在两轮完整求解后只用相同隔离 checker 检查有效原单解转到等价单、变化单，以及有效等价单解映回原单。至多 8 × 2 侧 × 2 轮 × 3 次 = 96 次，不计求解或模型请求。缺合法源解的检查原位记缺。配送按客户循环编号双向替换。装载按订单倒序改名，同时更新车辆订单和分配表。真实变化时沿用原解，不做修复。等价必须保留可行性和目标，另按实际车辆核载重变化。
- 配送下界单逐客满载，核整数往返和及车数。装载只一小类，核每单折托、分车与车型成本，真实变化后至少增加一车，下界单核一辆 T10 的可达成本。按[构造约定](../p6_transfer_pilot/inputs/design.md)核见证，不以指定见证代替实际输出。
- 以独立 checker 的原始目标比较。配送按车队超限数及总距，装载按小类分车和成本，均字典序越小越好。两轮全部留存，按题、条件、先后次序列胜平负、不完整、原始目标和换序差异。相同版本、共享前序、等价单和重复测量不能视作独立样本。换序差异不能归因给顺序。评测侧复测不补研究者实收、行为判定或独立收益。

## 只读复核

[原始记录](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw)按 `r轮次-slot-槽号-p展示位-base` 或 `-candidate` 排列。每个位置的 `records/observation-000001` 下有请求、执行投影、原始解、检查输入、检查结论及计量，`map-条件` 下只保存换单检查。例见 [03 等价单首轮原树](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r1-slot-03-p1-base/records/observation-000001/checker.result)、[首轮送筛树](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r1-slot-03-p1-candidate/records/observation-000001/checker.result)和[次轮送筛树](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/raw/r2-slot-03-p1-candidate/records/observation-000001/checker.result)。[汇总原件](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/summary.json)的 records 保留每对两侧目标、次序、载重、映射与资源，differences 分列重复测量和表示差异。

在仓库根使用与原研究相同的 Python 3.12。仓库本页已增补结果。复算用私有目录内的[执行前版本](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay/design-and-readback.md)及[执行脚本](replay.py)、[复算脚本](replay_analysis.py)的逐字节副本。私有目录的 replay.md 是执行前版本为配套复算所留的同内容副本。以下操作均不执行求解和映射进程。

```bash
R=scion/experiments/v0.5/p6_transfer_review
P=scion/experiments/v0.5/p6_transfer_pilot
B=/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226
D=/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/replay
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$B/source/scion:$B/source:$PWD/scion:$PWD:$PWD/$P:$PWD/$R"
cmp "$D/replay.md" "$D/design-and-readback.md"
cmp "$D/replay.py" "$R/replay.py"
cmp "$D/replay_analysis.py" "$R/replay_analysis.py"
"$PY" -B "$D/replay_analysis.py" check
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$R"/test_replay*.py
```
