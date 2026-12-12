# P6 独立正式对照终态、故障复现与后续方案

2026-12-12 记录终态，12 月 13 日补双评、[原件冷存](#故障原件冷存与恢复)和[跨轮复算](v05-p6-material-reuse-diagnostic-20261213.md) · 北京时间 · [12 月 8 日预注册](v05-p6-formal-replication-preregistration-20261208.md) · [P6 原验收标准](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md)

## 终态

12 月 10 日 09:48:47 停在 `formal_storage_floor`。300 槽中 222 启动，78 未运行。
共 9,492 次 Scion 物理派发，753 段正式评价。72 槽正常完成并晋升，
106 槽正常结束且无候选，43 槽触及本地调用上限，1 槽基础设施失败。
其中 3 槽在耗尽调用前已晋升，核实的晋升总数为 **75**（Warehouse 56、CVRP 19）。
两项 E3 对照均为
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

## 双评与主终点

12 月 12 日预先登记两位使用相同 GPT-6 基础模型的 Codex 评审。各自从独立空上下文
开始，分开写入，均未操作被评实验。隔离依靠上下文与访问指引，同一主机账号并无
额外的操作系统隔离。两位各自完成五个合成校准案例，五项判断与三个原文锚点全对。
两人收到同一盲包、任务参考、证据定位、时序与规则，未收到运行映射或对方意见。
12 月 13 日先分别封存两份初评与附页，再做原件和语义对账。
[评审登记](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviewer-appointments.json)
· [校准记录](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/calibration-result.json)
· [甲初评及附页](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/sealed-a)
· [乙初评及附页](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/sealed-b)

盲包覆盖 300 槽、9,492 份调用轨迹。按冻结分配与渲染逻辑生成，外部脚本对
1,200 个带 block 编号的遮盖串先按编号过滤，另 6 个始终保留，再按原顺序替换。遮盖只引入
`X`，所有匹配串均不含该字节，替换不会创造新的匹配。对组合标签、全分配标签和
8 份原生样例与未过滤循环比对。两个操作端表单绝对路径在展示时统一指向本地空表。
凭据检查、时间遮盖和引用位置规则不变。两处索引外引用另核实为原响应的备选理由
和测试源码片段。全部引文均需回查未改动的原件字节。
[生成方法](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/render.py)
· [实际展示记录](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/presentation.json)
· [额外字段定位](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/additional-locations.json)

|评审|整体支持 / 不支持 / 缺证|任务相关|证据范围|下一步|原件引用|
|---|---|---|---|---|---:|
|甲|152 / 70 / 0|152 / 0 / 70|152 / 0 / 70|152 / 0 / 70|1,198|
|乙|170 / 52 / 0|172 / 27 / 23|172 / 0 / 50|170 / 0 / 52|1,802|

分项列依次为支持、相反、证据不足。甲对没有合格整链的槽统一将分项记为不足，
乙也记录部分成立和相反的维度。分项不能跨评审拼接。222 个已启动槽中，146 槽
两人均支持，46 槽均不支持，30 槽整体判断分歧。共同支持者有 10 槽选择不同原文，
其余 136 槽逐一核对两人实际选中的断言、条件、证据顺序和行动。
CVRP 60 槽由已知运行背景的操作端核对，Warehouse 76 槽由独立上下文仅凭两份
锁定稿及盲包核对。两份原始评分不作修改。对账不增加第三票。
[原始分项和交叉计数](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/initial-counts.json)

冻结工具验过 444 份评审、3,000 条引用，原件检查全部通过。136 个相同区间中
135 个语义一致。盲号 118 第 4 条回复里，甲认定 Phase 1 应用输入中的大类键，
乙认定同一小类占车次数受大类与片区组合数约束。两者指向同一个三车回退动作，
但第二个断言还需要数量下界的证据，按不同主张计。最终 **135 槽共同支持、
46 槽共同不支持、41 槽分歧、78 槽未运行**。41 项分歧在主分析中取零，进入
缺证敏感性。78 个未运行槽按冻结程序以确定的零产出保留在分母，不能把敏感性界
解释为对补跑这 78 槽的预测。

**实际盲法失效。** 甲乙各自对全部 222 个已启动槽都正确推断出 A/B/C。
同源模型可能共享对题目及评分标准的偏好。双方隔离和字节通过都无法排除这一偏差。
[原生审计](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/actual/native-review-audit.json)
· [逐槽语义理由](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/actual/semantic-reconciliations.json)
· [复核汇总](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/summary.json)

例如盲号 189 第 14 条响应按逐边整数计价得出固定闭环距离为 8，但把其中一边
的几何长度误写成 2。两人都只接受整数结论。第 21 条笔记把该边更正为 √5，
几何和约 9.0486，单边取整仍为 2。静态纠错不能证明交换算法实际运行或改善。

### E3 两项对照均不完整

各格为共同支持数，每格分配 25 槽。分层和总计均按原分配计算。

|任务|每臂启动数|A 基线|B 当前会话观察与材料|C 再加入跨轮延续|
|---|---:|---:|---:|---:|
|CVRP 诊断|18|16|16|16|
|CVRP 开放|18|2|5|5|
|Warehouse 诊断|19|16|16|16|
|Warehouse 开放|19|6|12|9|
|合计|74|40|49|46|

每层均覆盖三个任务。数值单位为百分点，按两项对照校正，置换检验各抽样 100,000 次。

|对照|差值|配组同时区间|半宽|按任务聚类区间|分歧敏感性界|置换 p|
|---|---:|---|---:|---|---|---:|
|B−A|+9|[+0.86, +17.14]|8.14|[−15.84, +33.84]|[−7, +19]|0.01232|
|C−B|−3|[−9.25, +3.25]|6.25|[−17.49, +11.49]|[−13, +12]|0.37551|

两项点估计都低于预定的 +20 个百分点，按配组的算术分类均为
`does_not_support_target_gain`。按任务聚类时 B−A 的分类变为 `insufficient`。
两项分歧敏感性界都跨零。共享代理故障及存储停批使最终分类均为
`incomplete`。不能据此确认观察有效、延续有害或排除实际增益。两轮正式批次
分别保留，不合并、不续跑、不挑前缀重估。
[冻结程序的完整分析](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/actual/native-incomplete-analysis.json)

两类诊断合计每臂贡献 32 槽，共同支持数的臂间差异全来自开放研究。全部 41 个分歧
也都出在开放研究。按配组第 1、2、3 位分别有 46、43、46 槽共同支持。106 个
无候选槽有 75 个形成合格判断，75 个实际晋升槽有 46 个形成合格判断。研究判断和
算法晋升分别报告。逐槽外层墙钟合计 205,853.98 秒，32 槽输入和输出 token 缺计量，
已知合计分别为 189,541,958 和 4,256,673。模型按注册的 6.2 Sol 配置运行，
后端权重版本不可独立确认。

## 正式晋升与 P7 交接复核

首版把操作台账中的 `completed` 当成全部晋升，漏掉了第 21、85、147 槽。
三槽均为 Warehouse 诊断 C，均在第三段 frozen 评价后晋升，之后触及调用上限。
复核逐槽读取终态版本、最后一次晋升、同一分支的 Contract、Verification、canary、
Protocol 和 Decision，并核对实际求解源码与完整 champion。原 `resource_stop`
处置不变。按原分配导出 300 行交接，冻结的 `handoff` 命令复算结果逐项一致。
[提名汇总](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/p7-exposure-postrun/nomination-summary.json)
· [逐槽机会和证据](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/p7-exposure-postrun/nominations.json)
· [交接表](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/p7-exposure-postrun/handoff-cli.json)

|问题|进入正式评价的候选链|入段时剩余额度足够走最短晋升路径|A 晋升|B 晋升|C 晋升|
|---|---:|---:|---:|---:|---:|
|Warehouse|179|97|19|18|19|
|CVRP|199|98|7|8|4|

Warehouse 最少需三段，CVRP 最少需四段。表中同一槽可进入多条候选链。
按槽计 75 项可核验提名、106 项无候选、41 项提名不完整、78 项未启动。
六个 P7 预留位置中，第 7–9 槽 CVRP 和第 10 槽 Warehouse A 均无候选。
仅第 11、12 槽 Warehouse B/C 有提名，其他 73 项未获确认预算。

评测侧复查 753 份正式指标、8,766 条实例侧路径、2,640 份公开索引与 6,823 份
B/C 轨迹，核对了 329 个不同回读区间，其中 290 个覆盖完整正文。本批识别范围内
的实际曝光缺口为零。合入已登记历史、预先可见输入和保留源码后，CVRP 人口
37 条、两项 Warehouse 各 41 条面板路径未见路径、字节或归一化冲突。
原批次 268 条实际路径仍无从复核，三个检查均为 `unverified`。静态检查也无法
排除任意编码或动态推导的语义同例。独立确认启动数为零，E4 保持待证。
[实际曝光审计](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/p7-exposure-postrun/aggregate.json)
· [历史缺口](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/p7-exposure-postrun/unresolved-endpoint-proof-audit.json)

## 观察和跨会话回读

每臂分配 100 槽，均启动 74 槽。下表按原始响应计请求，按执行记录计实际启动。
完整有效指 subject 返回完成、完整捕获且数据有效。分析脚本的完成另计。

|臂|发出 observe 的槽|请求|subject 启动|完整有效|analysis 启动并完成|test_patch 请求|
|---|---:|---:|---:|---:|---:|---:|
|A|0|0|0|0|0|149|
|B|16|17|15|12|2|142|
|C|9|22|18|14|1|137|

第 193 槽另有 3 次分析请求在启动前收到 `INPUT_INVALID`。7 次 subject 受限且仅
部分捕获。19 次 C 臂实际观察中包含同一槽多次试验。受限输出、工具请求和
正式评价分别登记。只有证据能支撑判断且实际影响选择时才可能形成研究结论。

C 臂有 57 槽、77 次后续 H 在首个请求中收到非空、可用、类别为源码和输入之外
的旧条目并获得模型回复。这个口径包含请求和脚本，只衡量可见机会，未筛选内容
是否相关。63 槽取得延续目录下的 206 个非空回读区间，其中 202 个是源码。
按槽内路径与起止位置去重，89 个区间首次出现时还在第一轮 H。只看第二轮及
以后 H 首次获得的 117 个区间，53 槽中共有 113 个源码区间和 4 个其他正文区间。
源码可以用于核对继承条件，目录读取总数会高估对先前研究结论的查阅。
下表逐一复核 4 个其他正文区间、交付字节与后续动作。序号从槽内第
1 条原始 trace 起算，交付指结果已进入请求的时点。

|槽|交付|后续 H 的实际表述与限度|
|---|---|---|
|21|第 32 条，先前的 subject 输出|第 47 条讨论题面约束反例及正式历史。未见将该次完整执行结果用于选择的明确链条。|
|105|第 40 条，上一 C 的笔记|第 51 条核对保留源码，排除未落地的 merge 重试，转向 DestroyRebuild，并限定先前两次观测的解释范围。|
|139|第 23 条，先前的 subject 输出|第 31 条再请求实测，第 44 条比较同 seed 的两次装载观察。所述范围仅覆盖这组公开数据。|
|193|第 44 条，上一 C 的笔记|第 50 条区分 SWAP* 草稿与当前保留源码，明确有限 A/A 诊断不能给出效果量或功效。|

上述 4 个不同区间均与早先实物逐字节相符。第 193 槽第 67 条又收到同一笔记，
合计 5 次实际交付。[后续 H 复算](v05-p6-material-reuse-diagnostic-20261213.md)另查可见内容、分支和引文时间。这些记录可以定位进一步复核的链条，
无法单凭回读断言改变行动的原因，也不单独给主终点加分。分配、实际机会、回读与
双评结论需分开看。
[过程计数](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/process-summary.json)
· [逐槽会话与回读](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/reviews-ops/process-rows.json)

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

### 12 月 13 日双评副本归档

完整盲包的磁盘分配为 14.94 GiB。冷存归档 251.54 MiB，在线保留元数据和
504 份引用文件共 269.57 MiB。压缩前用原件审计，压缩后用在线目录复算审计和
整份正式分析，输出逐字节一致。另在新目录还原全部 150,928 个文件，比较完整
归档，复核 9,492 条轨迹及全部原件引用，审计结果一致。仅清除本次解包副本。
此步骤回收 14.43 GiB 评审临时占用，不能计入相对上次清理后的净新增空间。
[压缩记录](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/actual/retention/compaction.json)
· [完整还原核验](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/actual/retention/restore-check.json)
· [精简目录复算](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/reviews/actual/retention/after-compaction-analysis.json)

日常核对已引用证据，直接使用在线目录即可。需要回看未引用盲包文件时，
下面命令把完整盲包解到新目录的 `packet/` 下。预留约 15 GiB 解包空间及主机余量。

```bash
study=/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208
operator=/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator
python=/home/clawd/miniconda3/envs/claw/bin/python
"$python" -B "$operator/compact-review-packet.py" "$study" --restore-to "${RESTORE_DIR:?set a fresh absolute path}"
```

### 12 月 13 日故障原件压缩和还原试验

演练当时按预注册的就地留存要求，原件全部在线。试验限定在第 197、206、215、222 槽。
核对这四槽没有成功响应、研究子进程和正式评价，索引仅含源码和输入投影。
按槽排除首末文件、所有初评引用和第 206 槽的 400 报错。其余 746 份无可用账户
401 轨迹和 749 份会话索引共 9.94 GiB。该子集来自故障期的 10.67 GiB，
没有覆盖全部故障期文件。

每槽一卷，存储相对路径。依次进行 zstd 完整性测试、tar 与原件比对、独立解包、
全量清单和文件内容及权限比较。四卷共 **75.41 MiB**，1,495 个成员全部还原通过。
只移除试验产生的解包目录。四份压缩卷继续保留，原始文件移除数量为零。
全部 9,492 条原始轨迹、222 份终态及 222 份源码留存清单仍可读取。
[试验边界](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/incident/scope.md)
· [逐卷结果与清单](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/incident/rehearsal.json)
· [最终核查](/home/clawd/research/scion-experiments/v05-p6-recovery-preflight-20261212/maintenance-20261212/incident/final-check.json)

此前演练结束时可用 33.84 GiB。以下记录演练完成后按用户明确要求执行的留存变更。

### 故障原件冷存与恢复

2026-12-13 北京时间，仅对已核验的四槽 1,495 份故障文件采用压缩保留。这是终态后的就地留存例外。原预注册、故障、调用、分母、评分、提名与曝光结论不变。四份 tar.zst 和各卷路径清单已放在[本批私有归档目录](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/incident-archives)。原演练路径与该目录是同盘硬链接，只有一份物理数据，没有异盘备份。

释放前按清单比对路径、内容与权限，排除初评引用，确认研究已结束。暂移原件后再执行原生引用审计，逐字节核对通过才移除暂存副本。卷已在演练期写入，释放时可用空间从 36,343,541,760 增至 47,018,655,744 字节，实际增加 **9.94 GiB**，当时可用 **43.79 GiB**。与上述 300 槽均值情景仅相差约 0.06 GiB，高用量情景仍差约 8.12 GiB，尚未计入新部署峰值。

- 8,746 条轨迹在线，另有 746 条重复 401 轨迹和 749 份会话索引在卷中。四槽首末、400、初评引用、所有成功响应、222 份终态和源码留存清单仍在线。引用审计和完整统计分析均与归档前逐字节一致。
- [空间变化](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/incident-archives/release-20261212T163746Z.json) · [释放后复核](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/incident-archives/post-release-check.json) · [独立目录恢复与二次运行](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/incident-archives/standalone-restore-audit.json)。恢复脚本和所需辅助脚本在归档目录内。首次独立还原 1,495 份，第二次核对全部文件，新增 0 份。
- 原生 `audit-reviews`、`analyze` 和[新材料诊断](v05-p6-material-reuse-diagnostic-20261213.md)可以直接读取当前留存。**重跑原全量过程脚本、曝光采集或任何按原路径枚举 trace 和索引的工具前，先恢复。** 仅遍历磁盘会漏算。执行恢复时保持研究空闲，预留 18 GiB 保护线和约 9.94 GiB 还原空间，已有冲突文件会使恢复停止。恢复后核对轨迹 9,492 条，保留压缩卷。

```bash
cold=/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/incident-archives
python=/home/clawd/miniconda3/envs/claw/bin/python
"$python" -B "$cold/coldstore.py" check
# 仅在需要恢复全部原路径时执行
# "$python" -B "$cold/coldstore.py" restore
```

复核期间首次生成曝光表缺少输出子目录，补建后全部生成并以 `--check` 逐字节复核。
交接脚本首次把终态中的相对源码路径当作绝对路径比较，改用冻结工具按本槽目录
解析后逐项复查。最后一次文件盘点初版假定未运行槽也有 `trace_refs`，改为仅对
已启动槽要求轨迹，并另核全部 300 项处置。上述调整只涉及离线复核工具。

## 后续正式验证方案（草案，尚未冻结或启动）

以下保留相同正式研究对象的资源估算。12 月 13 日[机制复盘](../../planning/v0.5/v05-research-review-and-p6-next-20261213.md)提出先验证前序材料在新条件下能否改变判断。小型诊断与正式效果对照分开。

1. **已有证据已结算。** 12 月 7 日和 12 月 10 日停批各保留原分母和停止原因。
   独立初评、原件审计、语义对账和分歧敏感性已归档。两批的 E3 都不完整。
   后续评审设计应正视工具与材料暴露分组，以及静态诊断和开放判断的差异。
   若调整评分规则，须在新批运行前独立说明并冻结，旧批结果维持原样。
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
   Warehouse B/C 两槽的晋升链和完整起点已复核。不能由其他晋升补位。本批
   未增加实例曝光缺口，历史 268 条实际实例路径仍缺证。新研究也只按每问题
   首个开放组三臂预留六位，最多 1,620 个
   求解子进程和 34,560 秒。先封存双评，按原条件独立确认后才判断最终验收与合并。
