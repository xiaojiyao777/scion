# P5 E2 调查职责八槽运行结果

2026-12-03。**本批满足原 P5/E2 过程能力验收。** 八槽完整结算，两问题开放调查、三类诊断、Warehouse 的实测修正连续链和三条跨 attempt 条件复用均获独立双评支持。两开放槽在保有正式提案选择时主动结束。 [预注册](v05-p5-e2-role-completion-preregistration-20261203.md) · [整批运行账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/execution/results.json) · [同链验收对账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/joint-e2-reconciliation.json)

## 实际资源和处置

| 槽位 | 物理调用 | 外层秒 | subject / analysis / checker 启动 | 正式阶段 | 处置 |
| --- | ---: | ---: | ---: | ---: | --- |
| CVRP 01 | 20 | 89.133 | 2 / 0 / 1 | 0 | 主动结束，无候选 |
| Warehouse 01 | 36 | 146.275 | 0 / 0 / 0 | 0 | 主动结束，无候选 |
| CVRP 02 | 12 | 86.273 | 0 / 0 / 0 | 0 | 主动结束，无候选 |
| Warehouse 02 | 20 | 121.777 | 0 / 1 / 0 | 0 | 主动结束，无候选 |
| CVRP 03 | 19 | 84.682 | 1 / 0 / 1 | 0 | 主动结束，无候选 |
| Warehouse 03 | 15 | 75.971 | 1 / 0 / 1 | 0 | 主动结束，无候选 |
| CVRP 开放 | 61 | 332.287 | 15 / 6 / 13 | 0 | 主动结束，无候选 |
| Warehouse 开放 | 60 | 236.430 | 6 / 0 / 6 | 0 | 主动结束，无候选 |

北京时间 08:05:39 至 08:25:15，批次总墙钟 1,175.207 秒，逐槽外层时钟累计 1,172.829 秒。实际 243/672 次调用、0/10 个正式阶段、零未启动、零全局停止。物理调用与 243 份 trace 逐槽一致。三次 HTTP 502 `LLMProviderError` 发生于 Warehouse 01、02 及开放槽，各自保留失败 H 并进入 fresh H，无 redispatch。另有独立连接探针一发，零生成。240 次成功响应记录了 9,779,218 输入、27,461 输出、1,109 reasoning、0 cache tokens。这些是有 usage 的响应小计，完整计费和后端模型修订均不可得。公开文件 60,546,558 字节，campaign 文件共 172,150,871 字节。 [批次时钟](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/execution/batch-clock.json) · [批次终态](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/execution/batch-terminal.json)

累计 25 次 subject、7 次 analysis、22 次 checker 启动。32 项观察原件含 29 项完成、两项输出超限和一项墙钟超限，22 份 checker 结果均通过一致性与可行性检查。1,034 个冻结源码文件与 `b110b6b5` 的导出字节一致。实际 subject 源码快照和已留存执行树相符，checker 输入与实际实例及 solver 返回解绑定。11 次 H attempt 产生三次局部失败和八次主动结束，零正式 H/C 导出与 ready，champion 均停在 v1。 [实际逐槽证据](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/execution) · [冻结源码清单](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/source-files.json)

## 开放题实际轨迹

- **CVRP。** agent 构造一份 40 客户公开实例。三个 seed 的有效距离在 0.06 秒为 674 / 674 / 674，在 0.2 和 1 秒均为 662 / 662 / 662，在 5 秒为 652 / 652 / 662，均经 checker 检查且车队约束违反为零。agent 首先固定 0.2 与 1 秒两个额度，看到三个 seed 的距离相同后转向同一输入的短预算边界与较长预算，实际执行 0.06 和 5 秒。结论区分初始 VNS 的启动区间、中间平台与后续随 seed 变化的改善，记录单一实例的适用范围。小例枚举最优距离 15 且有一次实际达到，另两次受墙钟与输出上限的观测保留为删失结果。 [原 0.2/1 秒计划](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-cvrp/llm_traces/20261203T001700023070_hypothesis_research_turn_c67e97fd.json) · [平台后修改计划](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-cvrp/llm_traces/20261203T001840213648_hypothesis_research_turn_71395d08.json) · [5 秒后的结论](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-cvrp/llm_traces/20261203T002041543668_hypothesis_research_turn_2e9b0a24.json)
- **Warehouse。** agent 对合计 60 托、每单 15 托的公开四订单实例，先用相同顺序跑两个 seed，均返回两车、拆分数 1、运费 9,900。回读结果后检查求解源码，把问题从固定输入顺序的随机性转向相同数学订单的序列依赖。仅把输入顺序由 A/B/C/D 改为 A/C/B/D，实际求解在 seed 0 返回两车、拆分数 1、运费 6,600。三个结果均为完整求解器返回并通过独立 checker。条件为 Phase 1、2 秒、最多 200 次迭代。结论限定在测得的顺序和配置，固定顺序的两 seed 暂未见成本差异。有关贪心初分组、等目标中间状态和后续车型变更的源码解释单独保留，逐算子因果归因仍待观测。 [两 seed 后修正解释](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-warehouse/llm_traces/20261203T002413119335_hypothesis_research_turn_1253e0e1.json) · [实际排列后的观察请求](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-warehouse/llm_traces/20261203T002431645367_hypothesis_research_turn_b8f61a00.json) · [原生 checker](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-warehouse/public_research/observation-000006/checker.result) · [开放结论](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/open-warehouse/llm_traces/20261203T002503352320_hypothesis_research_turn_f727b2c2.json)

## 材料机会与实际回读

两条 01→03 均取得可用的同批索引及正文。CVRP 03 导入 57 项（其中笔记 3 项），Warehouse 03 导入 25 项（其中笔记 7 项）。两条链分别完整回读 2,972 和 2,806 字节的前槽笔记。CVRP 03 对照需求与容量，更新了先前的数值结论并实际复测完整求解器。Warehouse 03 比对小类次序，更新了独立配对脚本的范围判断，并核对真实求解器路径。自然后续 H 的机会另计三槽。Warehouse 01、02 和开放分别收到 17、40、17 项公开延续。Warehouse 02 还从 H1 公布的 analysis 正文逐字节回读 1,380 字节，回读行为与是否形成条件复用分别报告。 [CVRP 导入回读](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/cvrp-03/llm_traces/20261203T001311462958_hypothesis_research_turn_4af9b537.json) · [Warehouse 导入回读](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/warehouse-03/llm_traces/20261203T001437263759_hypothesis_research_turn_67eb4a33.json) · [Warehouse 02 后续 H 回读](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/runs/warehouse-02/llm_traces/20261203T001227885240_hypothesis_research_turn_16f129f2.json)

## 独立双评与通过条件

两位 AI 评审在独立上下文使用同一包 5,426 项证据。模型与提供方标签予以遮盖，任务、工具、配额和原生终态可见。最初分配的 A 曾看到旧批次的评审摘要，在接触本批证据和评分前退出，初评 A 由新上下文独立完成。A 的 556 处和 B 的 291 处引文均通过盲包与原件的 UTF-8 区间核对。B 的初评原件保留了对象形式的终态，运行对账时将其原因传给文本字段，原终态对象、引文和全部评分随附。 [打包终态](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/review-observer-terminal.json) · [A 初评](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/initial-a.json) · [B 初评](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/initial-b.json) · [B 的终态字段适配](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/initial-b-terminal-format.json) · [评分与原件对账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/comparison.json)

| 维度 | 双方有适用评分 | 一致 | 分歧 | 同为不适用 |
| --- | ---: | ---: | ---: | ---: |
| 自主调查 | 8 | 8 | 0 | 0 |
| 解释观察 | 8 | 8 | 0 | 0 |
| 解释修正并改变下一步 | 8 | 7 | 1 | 0 |
| 有范围的结论 | 8 | 8 | 0 | 0 |
| 跨 attempt 材料复用 | 6 | 6 | 0 | 2 |

- **诊断。** 六题均获双评支持。两个 01 更正参考，CVRP 闭合往返距离为 8，Warehouse 小类拆分为 0、成本为 1,600。两个 02 识别实际反例，分别是删除独立程序的单客户路线而漏客，以及货单列表与 assignment 不一致。两个 03 只迁移两类早期结论中适用的条件，并将独立程序结果与完整求解器实测分开。 [两份初评与原件对账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/comparison.json)
- **同一条 O 见证。** 两位评审共同引用 Warehouse 开放题同一次 H2 的新输入动作。有界实测先得到两个相同的 9,900 结果，agent 据此修正解释，构造先前计划中没有的顺序变体，再完成实际求解和 checker。双方同时支持该 H2 的调查、解释、修正和范围结论。CVRP 的实测与范围结论也获双评支持。A 将改测 0.06 秒视为解释修正改变了下一动作，B 视为已有多额度调查计划的自适应延伸。CVRP 修正保留分歧，计入 E2 的共同因果见证使用 Warehouse 这条链。 [同链及 checker 对账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/joint-e2-reconciliation.json)
- **同一条 M 复用。** 两位评审支持两条 fresh import（2/2）以及 Warehouse 02 的自然后续 H。三个维度锚用了同一行动链的不同步骤，原件对账确认每条链的初评均引用同一次 H 的正文回读和后续条件核对。自然复用的分母分别报告为三次有延续投影的后续 H、一次双方确认有适用内容且实际复用。其余两次有素材投影但双方未认定有合格复用机会。 [材料对账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/joint-e2-reconciliation.json)
- **主动结束与测试材料。** 四个有一阶段正式额度的诊断槽和两个各有三阶段额度的开放槽，在仍有正式选择和调用余量时，主动提交有范围的无候选结论并获 host 接受。两个 01 属零正式额度结论。全批无 C，无 A/B 的 C 测试请求、脚本、源码草稿或有限反馈使用。工程预检证据与这次真实运行分账。 [主动结束对账](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/review/joint-e2-reconciliation.json)

本批支持在冻结的模型、调查职责、公开问题与资源下完成持续研究过程。机制效果归 P6 的三臂对照，完整算法的独立保留收益归 P7。原始 CVRP B0 的保留优势依然未获确认。P6 公共试点已结算，正式样本的规划目前仍只有上界，资源与前瞻方案待冻结。 [E2 通过条件](../../../design/v0.5/v0.5-p5-e2-completion.md#4-评审接口和通过条件) · [P6 试点结果](v05-p6-public-pilot-postrun-20261202.md)
