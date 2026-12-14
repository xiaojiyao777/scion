# 正式 P6 第三批独立对照预注册

2026-12-14 北京时间 · `v05-p6-formal-renewal-plan-20261214` · [本批原件][root] · [P6 设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md)

本次在任何正式槽派发前独立抽签并冻结全矩阵。12 月 7 日鉴权中断的 120/300 和 [12 月 8 日批次](v05-p6-replication-postrun-20261212.md)的 222/300 均保留全部失败与未运行，分别报告。第三批单独回答原 E3 的两个问题。[四槽新订单诊断](v05-p6-choice-preregistration-20261214.md)检验的是 C 草稿的证据提示，独立核算。正式批不使用该诊断的样本、效应、材料或提示，启动只看前序是否正常收尾和资源是否可用。

## 两个比较与分配

|比较|唯一增量|主指标|
|---|---|---|
|B−A|从无公开观察到可自主观察、实验和读取本次材料|每槽产出可核验研究结论的概率差|
|C−B|进一步开放同一 campaign 前序 attempt 的研究材料|同一指标的概率差|

沿用 12 份任务和参考，CVRP、Warehouse 各有诊断与开放两层。四层各在三题中有放回抽取 25 组，同组三个槽共享任务和完整起点，各自从空研究状态独立启动，组内随机排列 A、B、C。100 组固定串行，不换题、不补槽、不合并旧批。按同模型 pilot 原规划，每层 24 组时 C−B 半宽为 0.20292，25 组时 B−A 和 C−B 分别为 0.18902、0.19825。四个固定种子、逐槽预算及可复算入口见[分配说明](../../../experiments/v0.5/p6_renewal/allocation.md)、[实际分配][assignment]和[执行计划][plan]。

框架 `b8b027db144795fc4f12fd31052612365486a525`，模型 `gpt-6.2-sol`、high、本机代理，后端修订未知。三臂均为 `formal_target` 四正式阶段。关闭 C 证据提示、提前结束 C 以及两项新索引实验开关。所有待评、正式与 held-out 数据仍按原权限隔离。[科学输入][freeze]和[部署文件][deploy]在测前共同生效。生成时的候选文件继续保留离线标志，不能单独用于启动。

## 预算与停止

150 个诊断槽每槽最多 48 次物理调用、1,800 秒，150 个开放槽每槽最多 192 次、7,200 秒。全批 **36,000 次、1,350,000 秒（375 小时）、1,200 正式阶段**，不转移余额。SDK 和框架自动重试均为零。另限一个独立最小生成探针。B/C 公开墙钟与 CPU 总上限为 210,000 和 138,000 秒，subject、analysis、checker 各 12,000 次。250 GiB 是各槽公开写入上限之和。磁盘准入另按实际留存峰值估算。

1. [队列](../../../experiments/v0.5/p6_renewal/pacing.md)只等四槽载体退出一次。核对四行已运行处置、无共享停止且未越预算。两次复查新目录、存储和代理额度，再核模型目录、路由与探针。启动前失败保留 300 行未运行。队列登记和真实运行分别取证。
2. [容量测算](../../../experiments/v0.5/p6_renewal/capacity.md)按旧批 195 槽回放，另抽 12 格测压缩。首发要求至少 39,213,492,148 字节（36.52 GiB）和 20 万空闲 inode，首个诊断组原准入 22 GiB，执行中原 18 GiB 保护线随盲包需求上调。已[清理废弃测试副本][retired]约 2.35 GiB。容量预测可能被并发写入或材料增长打破。
3. 组间仅对已结算三槽执行[压缩、实解验证与恢复](../../../experiments/v0.5/p6_renewal/cold.md)。保留原始轨迹、指标和终态，六个 P7 位置全留。末组保持展开。同盘留存无法防磁盘整体损坏。封存终态后先运行 `cold.py --all-reviews` 复原盲包所需公开树，按需再恢复其他原件。
4. 首次准入要求活跃窗口余量至少 15%。运行中在组前低于此值时等到报告重置后 120 秒。批次单调墙钟从首槽准入计起，包含等待和冷存。若无法容纳等待、额度状态不可核实、代理不可用、鉴权或用量失败、存储或隔离失败、模型漂移、正式绑定或终态异常，按冻结路由停止。记录原槽、具体原因及所有未运行行。单槽局部失败、无候选和无收益原样保留。不得重启已停批次。供给窗口无法保证 300 槽均能运行。

## 验收与独立确认

两位独立评审各用新盲号，根据[冻结规则][policy]先分别封存完整初评。再对照同一最早可核验结论的原件字节、语义、覆盖范围与下一步，记录工具痕迹带来的猜臂及盲法限制。可核验的负结论和有据放弃同样计入。另查材料是否实际改变假设、测量或行动，尤其是实测后修正解释的轨迹。读取次数、工具调用和提交本身均不构成研究结论。

全分配为分母。分歧、缺证和未运行在主分析记零并作未知上下界。四层等权配对差，两项双侧 97.5% 区间按 Bonferroni 同时覆盖 95%，另报随机化与任务聚类敏感性。按原分析逐项判定。支持实际增益须满足点估计至少 +0.20、区间下限大于零、未截断半宽不超过 0.20、未知敏感性方向不翻转。不支持达到设计增益须区间和敏感性上界均低于 +0.20。其余为证据不足。共享中断或证据边界破坏时 E3 仍不完整。

只[预留][p7] Warehouse 第 2 组、CVRP 第 4 组，最多六个位置。仅该槽终态正式晋升的完整 champion 与原槽实际完整起点可配对。P7 待 P6 双评、逐槽交接与实际曝光核完后独立确认，不得补选。历史 268 条路径缺证继续单列。P6 研究产出不证明求解质量提高。

## 测前核验

已复核 300 条命令、[36 种真实 CLI 首轮投影][render]和[两题 72 份正式实例][grid]。评测侧[计划曝光核对][exposure]覆盖 1,054 个源码文件、101 个输入和配置文件、6,298 个已知路径，已核范围未见面板冲突。实测组间冷存恢复 20 棵树、8,636 个成员。离线 HOME、网格比较、只读目录改名及进程退出监听的初次问题和修正保留在上述分配、冷存、队列说明中。[最终离线测试][tests]通过 86 项。后续现场记录与双评结果另记。

[root]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214
[assignment]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/assignment.json
[plan]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/run-plan.json
[freeze]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/freeze.json
[deploy]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/deployment.json
[retired]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/retired-test-copies.json
[policy]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/private/review-policy.json
[p7]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/p7-preallocation.json
[render]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/check-render.json
[grid]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/grid-and-alias-audit.json
[exposure]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/private/check-p7-planned-exposure.json
[tests]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/final-preflight-tests.log
