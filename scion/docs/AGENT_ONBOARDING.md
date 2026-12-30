# Scion 的研究模型与源码入口

按[项目入口](../../AGENTS.md)继续读[当前状态](status/current-state.md)、[任务](../TASK.md)及[专题索引](READING_PROFILES.md)。本页只解释相对稳定的机制。

## 一次研究如何延续

持续问题由 `research_input.current_question` 表达。研究 agent 负责选择假设、反例、试验和实现。它可以跨 attempt 和分支研究同一个问题。一次 attempt 最多导出一个假设 H 和一个与获批 H 绑定的代码提案 C。完整树可以在正式筛选未胜出后继续作为本分支已验证的研究起点。未通过正确性验证的草稿不能成为可执行头。分支过期按已有树协调，禁止回放旧补丁、合并兄弟分支或恢复已终止的运行。

- **研究侧。** H 可读取完整安全源码和允许的历史。显式开启 O 后能在公开输入上观察，subject、分析脚本、独立 checker 各自隔离。开启 M 后 H 能按索引读已关闭会话的公开材料及显式导入。材料不完整应显式暴露缺失。fresh import 仅带材料，预算、调度和终态均不恢复。
- **代码侧。** H Contract 通过后才给 C 绑定 base、获批假设及本 H 选定的合法交接。C 能调查自己的草稿、测试、修订和读自身材料，无通用历史浏览。观察结果不能解除 exact-falsifier veto。成功的 ready 立即导出，导出后不可修补。符合条件的 investigation 可分别开启[证据提示与普通轮放弃](operations/experiment-runbook.zh.md#c-的研究选择)，默认均关闭。C 放弃只结束本次 attempt。
- **可选对照与判断。** [三项独立选项](../design/v0.5/v0.5-p6-controlled-inquiry.md)默认关闭。H/C 可以自选原条件复测。C 放弃时可另写公开理由供以后 H 读取，审计理由仍私有。自建反证实验只提供可选提示，评测样例与判据不随提示下发。
- **证据交付。** [持续判断](../design/v0.5/v0.5-p6-research-continuity.md)允许 H/C 自选读回刚写的笔记。C 还可按新地址一次读齐 H 选定的一组状态、请求与独立检查。单次读全不能代替同条件复测。本人改判、H 预测后 C 核验、后继独立采用分开判断。[可选公开回读和导航](operations/experiment-runbook.zh.md#公开结果与材料延续)均默认关闭。原始输出、成功请求里收到的正文、研究者据此改变解释和行动分别核对。后续 H 取得的旧材料不能追溯成先前会话已读。
- **提交前的取舍。** [两个默认关闭的选项](../design/v0.5/v0.5-p6-research-choice.md)允许 C 在原动作中自愿写私有说明，或自行比较本次编辑基线与当前稿。说明仅在本会话用户区和原审计可见。完整配对只交付两侧检查。选题、测量、解释及行动归研究者，评审在事后另核证据。
- **输入与时点。** [两项独立选项](../design/v0.5/v0.5-p6-followup.md)默认关闭。H/C 可以比对已可见的两份公开输入。调查可在首位 C 具有提交资格的首个普通请求中给出事先固定的公开订单。资格和即时提交不变。按输入原件核对交接与实测，分别检查揭示前的预期和实收后的行动。
- **正式评价。** Contract 限定提案，Verification 检查正确性与可行性，Protocol 在指定 split 和 seed 上评测同一候选，Safe Features 进入确定性 Decision。研究材料、诊断评价、候选晋升、独立保留收益分别记账。held-out 输入、指标细节、参考答案及私有评审不得回流 H/C。
- **资源和停止。** 默认 formal_target 的 rounds 统计正式评价段。请求、attempt、候选和阶段分别计数。显式 investigation 下未导出 H 的获配 H 可 conclude_research。结论须完成发布，不能覆盖故障、资源停止或中断。普通 abstain、abandon、测试失败和调用耗尽各自记录。按实际 typed outcome 区分局部拒绝与整批停止。

## 从一次真实调用查源码

下表链接均为当前仓库路径。查看当前基线和实验冻结源码是否有差异，尤其是模型提示、重试策略、可见字段与预算。

|要核对的事实|入口|
|---|---|
|谁获配，发生几次尝试|[组成](../scion/core/campaign_composition.py) → [循环](../scion/core/campaign_loop.py) → [分支步骤](../scion/core/branch_step_runner.py) → [提案路径](../scion/core/explore_step/pipeline.py)|
|agent 看见什么、实际做了什么|[安全快照](../scion/proposal/context_snapshot.py)、[H](../scion/proposal/hypothesis_research_session.py)、[C](../scion/proposal/code_research_session.py)、[提示](../scion/proposal/engine/)、[传输](../scion/proposal/llm/)|
|公开执行和材料|[控制器](../scion/observation/controller.py)、[隔离](../scion/observation/sandbox.py)、[排除清单](../scion/observation/exclusions.py)、[角色与交接](../scion/observation/session.py)、[材料](../scion/observation/materials.py)、[延续](../scion/observation/continuity.py)|
|候选是否合格、收益是否成立|[Contract](../scion/contract/gate.py) → [Verification](../scion/verification/gate.py) → [Protocol](../scion/protocol/evaluation.py) → [Decision](../scion/core/decision.py) → [收尾](../scion/core/decision_finalizer.py)|
|完整树、历史与证据|[分支](../scion/core/branch.py)、[晋升](../scion/core/promotion_service.py)、[事件](../scion/core/evidence_recording/)、[研究历史](../scion/core/research_history.py)、[谱系](../scion/lineage/registry.py)|
|通用与问题职责|[问题接口](../scion/problem/)、[配置](../scion/config/)、[组装](../scion/core/problem_runtime.py)、[Warehouse](../problems/warehouse_delivery/problem.yaml)及[装载求解器](../../surrogate/)、[CVRP](../scion/problems/cvrp/)及[算法](../scion/problems/cvrp/policies/)|

工程测试验证可用和拒绝路径。E2 要看真实 agent 在同一证据链上改变行动。E3 要看预分配同期对照。E4 要看完整求解器相对于指定基线的独立确认。报告与原件冲突时沿实际调用、步骤、源码和原始指标复核，记录差异。
