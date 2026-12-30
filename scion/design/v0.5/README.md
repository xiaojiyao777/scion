# Scion v0.5 持续算法研究设计

2026-12-30 · [状态与原件](../../docs/status/current-state.md) · [下一步工作](../../TASK.md) · [机制复盘](../../docs/planning/v0.5/v05-research-review-and-p6-next-20261213.md)

**围绕持续算法问题，自主观察、实验、修正解释，再决定是否提交正式 H/C。** P0–P4 和 P5c 已接入，O/M 默认关闭。P5 已取得 E2 见证。P6 和 P7 具备评测工具，正式机制效果和独立算法收益尚未验收。下列设计保留起草时的假设与约束，进度以当前证据为准。

## 本轮离线设计与验收

- [实测输入与后续订单出现的时点](v0.5-p6-followup.md)定义自选比对与首位 C 首次可交时的普通订单交付。[旧订单核对和两题六条脚本](../../docs/experiments/v0.5/v05-p6-followup-offline-20261230.md)均已完成。
- [同一可提交稿的后续订单对照](v0.5-p6-boundary.md)分开核主动发现、面对反证的决定、H 命题的交接和 C 的实际承接。[两题离线验收](../../docs/experiments/v0.5/v05-p6-boundary-offline-20261229.md)已完成。
- [实测后的研究选择](v0.5-p6-research-choice.md)及[评价校准](v0.5-p6-research-decision-assessment.md)分开核实测前取舍、实际提交或修订、严格改判和对相反结果的反应。[时序复盘](../../docs/experiments/v0.5/v05-p6-ready-audit-20261229.md)和[离线验收](../../docs/experiments/v0.5/v05-p6-research-choice-offline-20261229.md)说明为何保留即时 ready。
- [研究判断与正式三臂](v0.5-p6-research-continuity.md)分别核对[本人判断](v0.5-p6-judgment-persistence.md)、[跨角色验证](v0.5-p6-cross-role-evidence.md)和[自愿发表](v0.5-p6-voluntary-publication.md)，沿用 E3 原主终点。[离线结果和正式 pilot 准备](../../docs/experiments/v0.5/v05-p6-research-continuity-offline-20261227.md)

- [P6 区分实现诊断、反证和判断传播](v0.5-p6-evidence-calibration.md)与[校准结果](../../docs/experiments/v0.5/v05-p6-evidence-calibration-20261227.md)核对同一作者的实测、事前预测、随后行动，以及公开判断的实际接收机会。

- [P6 自选对照与判断延续](v0.5-p6-controlled-inquiry.md)承接[十二槽双评](../../docs/experiments/v0.5/v05-p6-transfer-pilot-postrun-20261227.md)。分开验收[同预算实测](v0.5-p6-matched-observations.md)、[公开判断与放弃原因](v0.5-p6-judgment-continuity.md)和[自主反例实验](v0.5-p6-counterevidence.md)。[离线结果与失败记录](../../docs/experiments/v0.5/v05-p6-controlled-inquiry-offline-20261227.md)

- [自然前序和新条件配对设计](../../experiments/v0.5/p6_transfer_pilot/design.md)与[联合准备结果](../../docs/experiments/v0.5/v05-p6-transfer-pilot-preparation-20261226.md)覆盖 P4 交接原件、研究分配、故障回放和正式求解留存。[I9e 保管核对](../../experiments/v0.5/p7_research_custody/README.md)仍缺独立权限证据。

- [P6 平衡复测和交付](../../docs/experiments/v0.5/v05-p6-transfer-checks-offline-20261226.md)、[L14 校准](../../docs/experiments/v0.5/v05-p6-transfer-calibration-offline-20261226.md)及 [P7 正式执行隔离](../../docs/experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)已有离线结果。联合实证需另核新样本、全程保管和运行成本。
- [P6 跨条件选择与验收](v0.5-p6-transfer-decision.md)承接[八槽双评](../../docs/experiments/v0.5/v05-p6-loop-postrun-20261226.md)。[交接声明与权限](v0.5-p6-handoff-clarity.md)已离线核验，区分公开材料和仅供审计的放弃原因。
- [P7 逐格权限实测](../../experiments/v0.5/p7_isolation_rehearsal/README.md)发现默认路径文件隔离缺口。[I9 正式接入设计](../../experiments/v0.5/p7_isolation_rehearsal/integration.md)列出完整依赖、配对执行及故障验收。

- [P6 研究闭环与评价](v0.5-p6-research-loop.md)将实测、实收、适用性判断、修正和实际行动分别定位，保留原主终点。另见[校准与反例](../../docs/experiments/v0.5/v05-p6-research-loop-offline-20261226.md)。
- [实测结果交付](v0.5-p6-result-delivery.md)规定公开诊断传输、checker 和脚本回读。两项回读分别配置，须由 agent 主动选择。
- [跨 attempt 原件延续](v0.5-p6-continuity-evidence.md)规定 H 可选的全索引导航和多页读取，按原作用域追溯测量及当前输入。
- [P7 前瞻隔离](v0.5-p7-prospective-isolation.md)限定未来研究全批锁定后的独立抽样和物理权限核对，不适用于补救旧批。见[离线实测](../../docs/experiments/v0.5/v05-p7-prospective-offline-20261226.md)。

## 能力设计与验收

- [详细机制设计](v0.5-continuous-algorithm-research-design.md)：研究工作单元、观察动作、材料延续、H/C 边界、失败与资源语义，以及实施切片。
- [验收与对照设计](v0.5-research-mechanism-acceptance.md)：四层验收、A/B/C 对照、科学目标继承及启动前必须冻结的内容。
- [V3 对齐与模块验证计划](v0.5-v3-alignment-and-module-plan.md)：设计缺口、逐项蓝图对照、P0–P7 依赖与每个模块的设计退出条件；进度见当前状态。
- [P0 接口与边界合同](v0.5-p0-interface-and-boundary-contract.md)：具体动作 schema、资源配置、数据权限、H→C 时序、失败路由、12 项边界用例与 V3 扩展文本。
- [P1 公开问题执行设计](v0.5-p1-public-problem-execution.md)：可选 provider、runner/checker 协议、CVRP/Warehouse 具体输入与真实源码绑定、14 项用例及 P1/P2 验证依赖。
- [P2 隔离执行设计](v0.5-p2-isolated-observation-execution.md)：精确挂载、单进程后端、真实配置绑定、资源计量、当前材料存取与 S01–S12 联合验收。
- [P3 会话权限与交接](v0.5-p3-session-permissions-and-handoff.md)：H/C 角色、真实正式输入排除、材料安全投影、H Contract 后交接、失败路由和 T01–T12 验收。
- [C 证据提示与提前放弃](../../docs/planning/v0.5/v05-p6-code-choice-design-20261214.md)补充 P3 与 P5c 的可选接口。[离线验收](../../docs/experiments/v0.5/v05-p6-code-choice-offline-20261214.md)检验公开基线、实测反馈、决定时刻和后续调度。
- [P4 材料延续与 fresh import](v0.5-p4-material-continuity.md)：跨 attempt 权限、完整源码与公开投影、清理前保留、导入格式、缺失/失败路由和 M01–M12 验收。
- [P5 研究过程诊断与开放研究](v0.5-p5-process-assessment.md)：六项双问题诊断、隔离参考答案、双人评审、两项开放研究、显式资源/停止规则及 D01–D12；工程工具与真实 E2 分开验收。
- [P5b 实际研究记录](../../docs/experiments/v0.5/README.md)：固定矩阵的冻结输入、完整失败/无收益记录和过程验收；运行完成不等于 E2 通过。
- [P5c 可复查实验与持续问题会话](v0.5-p5c-question-session-and-materials.md)：测试材料回读、实际源码保留、错误测试复核、无候选结束的接口与 Q01–Q15。A/B/C 已接入；C 显式 investigation 生命周期先由 V3 采纳再实施，旧正式模式不变；运行验证见 TASK/current-state。
- [P5d 前瞻 E2 能力研究](../../docs/experiments/v0.5/v05-p5d-e2-preregistration-20261121.md)：P5c 后的新诊断、两问题开放调查、跨 attempt 复用机会和独立双评。该批首槽触发整批认证停止，未提供 E2 见证。[实际运行与评审](../../docs/experiments/v0.5/v05-p5d-e2-postrun-20261121.md)
- [P5 E2 公开观察的预留与失败恢复](v0.5-p5-e2-observation-reservation.md)规定两种观察模式的额度范围、逐项资源反馈及同一会话中的自主恢复。 [最小真实验证](v0.5-p5-e2-observation-recovery-verification.md)
- [v0.4 阶段收官依据](../../docs/planning/v0.4/v04-stage-review-and-v05-research-mechanism-proposal-20261114.md)：M1–M5 与既有证据；详细机制以本目录的新设计为准。

[V3](../scion-architecture-v3.md) 仍是唯一架构权威，
[direct-runtime addendum](../scion-architecture-v3-v0.4-direct-runtime-addendum.md)
仍描述 v0.4 实现。V3 已显式采纳本轮公开研究扩展；具体功能、验收证据及尚未
接入的边界以 TASK/current-state 为准，不能把架构采纳等同于 agent 能力已开放。

旧 [Evidence Uplift roadmap](../v0.5-evidence-uplift-roadmap.md) 已由本方向取代，
仅作历史材料。它不构成收官前置条件或新的实验授权。

## P5–P7 评测合同与实验记录

[通过原 E2 的八槽结果](../../docs/experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md) · [两批 P6 终态索引](../../docs/experiments/v0.5/README.md) · [P7 交接](../../docs/experiments/v0.5/v05-p6-replication-postrun-20261212.md#正式晋升与-p7-交接复核)

- [P5／E2 真实研究能力收官设计](v0.5-p5-e2-completion.md) 定义独立双评、同一证据链、复用机会分母和有正式选择的主动结束。
- [P5 开放题正式额度诊断](v0.5-p5-e2-open-diagnosis.md) 以双问题四槽比较正式额度 0 与 4。已完成无 provider 预检，准备输入和运行命令随文链接。
- [P5 调查会话职责草案](v0.5-p5-investigation-role-design.md) 依据八槽未发起开放实测的轨迹，设计只改变调查职责表述的配对验证。
- [P6／E3 机制效果对照设计](v0.5-p6-mechanism-effect-design.md) 定义共同会话语义、同期三臂配组、主终点、公开试点与正式样本规划。
- [第三批正式 P6 预注册](../../docs/experiments/v0.5/v05-p6-formal-renewal-preregistration-20261214.md)沿用原 E3 比较。[C 证据提示诊断](../../docs/experiments/v0.5/v05-p6-choice-preregistration-20261214.md)单独考察新订单的提交或放弃决定。
- [P6 公开试点题池提名](v0.5-p6-public-pilot-preparation.md) 提供四层候选题、曝光范围以及可复算的 24 槽草案。
- [P7／E4 独立确认设计](v0.5-p7-independent-confirmation-design.md) 定义完整正式 champion 的预先提名规则、明确基线、未暴露确认人口和阶段判断。
- [正式 P6 与 P7 的离线准备](../../docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md) 记录正式题池草案、曝光台账、资源复算和提名交接演练。

各研究批次在各自实际启动前冻结资源、数据和执行范围，运行状态见[任务清单](../../TASK.md)及[实验索引](../../docs/experiments/v0.5/README.md)。
