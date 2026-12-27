# 按任务选读

从[项目入口](../../AGENTS.md)进入。按问题选最小的相关材料。跨模块任务可以沿实际依赖继续查阅，旧版本按需追溯。

|任务|从这里开始|何时继续深入|
|---|---|---|
|P6 四前序与八后继|[两阶段双评与终态](experiments/v0.5/v05-p6-transfer-pilot-postrun-20261227.md)、[实收、交接与票据](../experiments/v0.5/p6_transfer_review/README.md)、[平衡复测](../experiments/v0.5/p6_transfer_review/replay.md)|按[原分配](../experiments/v0.5/p6_transfer_pilot/README.md)区分本人实测、评测侧复测和独立确认。禁止重派|
|P6 跨条件研究验收|[交接、约束与平衡复测](experiments/v0.5/v05-p6-transfer-checks-offline-20261226.md)、[双评校准](experiments/v0.5/v05-p6-transfer-calibration-offline-20261226.md)|核对实际交付和限时波动。脚本举证、事后复测和模型行为分别记账|
|P7 正式执行隔离|[求解接口](../experiments/v0.5/p7_isolation_rehearsal/formal.md)、[正式测试](../experiments/v0.5/p7_isolation_rehearsal/verification.md)、[入口验收](experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)|核对两个入口的显式开关、受控工作树、输入、失败与留存。真实全程保管仍待验|
|P6 两题八槽真实研究|[预注册](experiments/v0.5/v05-p6-loop-preregistration-20261226.md)、[终态和双评](experiments/v0.5/v05-p6-loop-postrun-20261226.md)、[原件复算](../experiments/v0.5/p6_loop_live/README.md)|区分首次交付、本单有据提交、反证改判与事后复测。后续核验[交接边界](../design/v0.5/v0.5-p6-handoff-clarity.md)及[跨条件选择](../design/v0.5/v0.5-p6-transfer-decision.md)|
|P6 第二次判断与行动|[研究闭环](../design/v0.5/v0.5-p6-research-loop.md)、[验收校准](experiments/v0.5/v05-p6-research-loop-offline-20261226.md)|沿[交付](experiments/v0.5/v05-p6-result-delivery-offline-20261226.md)和[继承](experiments/v0.5/v05-p6-continuity-offline-20261226.md)分别核对真实请求与脚本。新选项均默认关闭|
|P7 独立数据|[前瞻设计](../design/v0.5/v0.5-p7-prospective-isolation.md)、[局部权限实测](experiments/v0.5/v05-p7-prospective-offline-20261226.md)、[I8 正式及固定执行冲突](../experiments/v0.5/p7_isolation_rehearsal/README.md)|按 [I9](../experiments/v0.5/p7_isolation_rehearsal/integration.md)核对正式入口。历史路径缺证和实际评测全程另验|
|P6 第三批与 P7 预留|[两段终态](../experiments/v0.5/p6_segment/terminal.md)、[分段双评及分析](experiments/v0.5/v05-p6-formal-renewal-postrun-20261226.md)、[材料和观察](../experiments/v0.5/p6_segment/observations.md)、[全分配交接及历史缺证](../experiments/v0.5/p7_renewal_audit/postrun.md)|[独立四槽双评](experiments/v0.5/v05-p6-choice-postrun-20261215.md)及[回读复算](../experiments/v0.5/p6_choice_review/README.md)与正式效果分开核算|
|12 月 14 日的 P6 两批研究|[现场查验](operations/experiment-runbook.zh.md#12-月-14-日两项-p6-研究)、[四槽 C 对照](experiments/v0.5/v05-p6-choice-preregistration-20261214.md)、[第三批正式预注册](experiments/v0.5/v05-p6-formal-renewal-preregistration-20261214.md)|[四槽独立双评](../experiments/v0.5/p6_choice_live/rubric.md)和[正式分配](../experiments/v0.5/p6_renewal/allocation.md)分开。按[组间规则](../experiments/v0.5/p6_renewal/pacing.md)与[还原范围](../experiments/v0.5/p6_renewal/cold.md)核对现场|
|C 依据什么提交或放弃|[接口与失败路由](planning/v0.5/v05-p6-code-choice-design-20261214.md)、[四槽证据与两题离线演练](experiments/v0.5/v05-p6-code-choice-offline-20261214.md)|[复算与测试](../experiments/v0.5/p6_code_choice/README.md)核对原件送达、同版草稿、提前放弃、后继 H 及全局停止|
|前序材料、同预算实测与正式候选|[新单 H/C 预注册](experiments/v0.5/v05-p6-handoff-preregistration-20261214.md)、[终态和独立双评](experiments/v0.5/v05-p6-handoff-postrun-20261214.md)|[复核入口](../experiments/v0.5/p6_handoff/README.md)区分 H 原树、C 基线、不同草稿、数值送达和正式筛选|
|核验公开算法建议和联合分析拒绝|[单一订单与分析输入设计](planning/v0.5/v05-p6-delivery-design-20261214.md)、[同预算结果与 C 权限](experiments/v0.5/v05-p6-delivery-offline-20261214.md)|[原件复算](../experiments/v0.5/p6_delivery/README.md)区分求解和端到端耗时、原型和实测树、草稿预检与正式提交|
|判断阶段、设计与 V3 一致性|[当前状态](status/current-state.md)、[复盘和下一步](planning/v0.5/v05-research-review-and-p6-next-20261213.md)、[分层验收](../design/v0.5/v0.5-research-mechanism-acceptance.md)|涉及 core 或控制边界时先完整读 [V3](../design/scion-architecture-v3.md)，再读 [direct-runtime addendum](../design/scion-architecture-v3-v0.4-direct-runtime-addendum.md)|
|改公开执行、权限、材料或停止语义|[P0–P5c 设计索引](../design/v0.5/README.md)、[调用路径](AGENT_ONBOARDING.md)|选对应模块、具体接口和失败用例，查 [tests](../scion/tests/) 中的 observation、public、development、research 系列和受影响的正式路径|
|P5 过程能力|[E2 判据](../design/v0.5/v0.5-p5-e2-completion.md)、[原八槽证据](experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md)|追查某次失败时从[实验目录](experiments/v0.5/README.md)定位那一批|
|持续问题、笔记引用与索引呈现|[接口和验收](planning/v0.5/v05-p6-inquiry-design-20261213.md)、[离线结果](experiments/v0.5/v05-p6-inquiry-offline-20261213.md)、[六槽真实对照与双评](experiments/v0.5/v05-p6-pursuit-postrun-20261213.md)|[复核入口](../experiments/v0.5/p6_inquiry/README.md)区分旧请求回放、真实材料的脚本交接和评测者的算法探针|
|本次输入、判断可见性与改判机会|[设计](planning/v0.5/v05-p6-focus-design-20261213.md)、[离线证据](experiments/v0.5/v05-p6-focus-offline-20261213.md)、[A 决策对象](experiments/v0.5/v05-p6-focus-a-postrun-20261214.md)、[B 继承与改判](experiments/v0.5/v05-p6-focus-b-postrun-20261214.md)|按[新批复核](../experiments/v0.5/p6_focus_live/README.md)及[离线复核](../experiments/v0.5/p6_focus/README.md)区分原始研究、脚本分支和评测者的算法对照|
|P6 机制效果与操作|[运行手册](operations/experiment-runbook.zh.md)、[设计](../design/v0.5/v0.5-p6-mechanism-effect-design.md)、[正式对照终态与归档](experiments/v0.5/v05-p6-replication-postrun-20261212.md)|按对应预注册核对冻结件。跨轮行为见[自然前序连续调查及结算](experiments/v0.5/v05-p6-continuation-postrun-20261213.md)、[四对迁移诊断及双评](experiments/v0.5/v05-p6-transfer-postrun-20261213.md)和[材料复算](experiments/v0.5/v05-p6-material-reuse-diagnostic-20261213.md)|
|P7 独立确认|[运行手册](operations/experiment-runbook.zh.md)、[设计](../design/v0.5/v0.5-p7-independent-confirmation-design.md)、[曝光与提名](experiments/v0.5/v05-p6-replication-postrun-20261212.md#正式晋升与-p7-交接复核)|只在评测侧查指定人口和完整树，核对基线、实际与可访问曝光及未证项|
|算法面、新问题、历史结论|[问题源码地图](AGENT_ONBOARDING.md)、[科学基线](status/current-state.md#scientific-checkpoint)|按问题读 spec、adapter、实际求解器、checker 和 protocol。需要历史设计时从 [v0.4](../design/v0.4/README.md) 查对应部分|
|文档与审查|[资料索引](README.md)和对应原件|状态页只存当前事实，TASK 只存目标和决策，设计、预注册、事后分析分开。保留失败和旧口径的出处|

针对实验工作，还要阅读运行手册及该批次的具体预注册、终态或复盘。以现场状态和冻结件核对日期、模型、源码及权限。只在需要时打开引用到的原始路径。
