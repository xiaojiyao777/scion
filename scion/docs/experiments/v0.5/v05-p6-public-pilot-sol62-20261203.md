# P6 公开试点 · 6.2 Sol

2026-12-03。用户确认直接推进 P6/P7 后，启动已完成离线验收的 6.2 Sol 同模型试点。使用 `4efb299c` 的完整普通源码和 `gpt-6.2-sol/high`。正式 P6 的两项三臂对照、0.20 最小实际意义与同时区间半宽门槛沿用原计划。6.1 Sol 试点的评分、样本推算与原始证据独立保留。 [实际计划](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/run-plan.json) · [6.1 Sol 试点结果](v05-p6-public-pilot-postrun-20261202.md) · [P6 设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md)

## 运行范围

复用原六道公开试点题。按新试点冻结的种子在 CVRP 和 Warehouse 的诊断与开放四层，各抽两个配组。组内 A/B/C 各一次，均为 fresh campaign，共 24 槽。组内同题、同完整算法起点、同正式配置、同预算。三臂共同使用 `formal_target`，每槽最多四个阶段。A 关闭 O/M，B 仅开 O，C 开 O/M。试点题池和正式题草案分开。 [实际分配](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/assignment.json)

| 全批上限 | 数值 |
| --- | ---: |
| 物理生成调用 | 2,880 |
| 串行墙钟小时 | 30 |
| 正式阶段 | 96 |
| 公开材料累计 GiB | 20 |
| subject、analysis 和 checker 启动数 | 各 960 |
| 外部独立确认 | 0 |

保持 SDK retry 和运行时重新派发为零。单槽局部拒绝、资源停机和无候选按原路由结算。批次上限、真实认证或额度故障、已确认共享基础设施或隔离问题、可确认模型漂移和用户中断均触发批次停止。余槽逐条登记 `not_run`，保留已有真实结果和失败。启动前保存原离线计划，两次核验实际槽位、源码字节和参数，授权更新仅打开这批试点的运行开关。 [启动前原计划](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/run-plan.pre-authorization.json) · [停机规则](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/stop-policy.json) · [离线验收](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/rehearsal-validation.json)

## 实际启动与评审

北京时间 12 月 3 日 21:29:44 首槽启动。`block-0001/A` 的首条 H 生成成功，客户端记录请求模型 `gpt-6.2-sol`，实际后端 revision 待可得证据核验。独立连接探针返回预期的 HTTP 400 `invalid_request`，生成计数为零。原生载体和终态打包观察器已启动。 [批次时钟](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/pilot-execution/batch-clock.json) · [首条 H 原件](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/campaigns/01-block-0001-A/llm_traces/20261203T132948206950_hypothesis_research_turn_c0c1efe8.json) · [盲包观察器](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/wait-for-review.py)

终态后，观察器生成带原件字节定位的盲包。两位评审独立保留初评，再核对同一具体判断、证据链与下一步，启用前瞻语义对账。缺证和分歧纳入未知敏感性。正式样本只取本批同模型的无符号不一致数及原精度要求，附实际成本、O/M 可用性和共同故障复核。若结算仍只支持规划上界，记录不确定的原因。 [本批双评口径](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/claim-anchor-guide.md) · [正式资源与 P7 交接](../../planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md)
