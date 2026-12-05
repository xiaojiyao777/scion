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

## 批次终态

北京时间 12 月 4 日 05:31:45 完成，批次墙钟为 8 小时 2 分 1.4 秒。24 槽均启动并结算，全批无共享停机。实际使用 960/2,880 次物理调用，计入 79/96 个正式阶段，其中 screening 58、validation 12、frozen 9。每槽的原生成本计数与 960 份 trace 一致。959 次响应成功，一次 `LLMFormatError` 留作原处置。全批请求模型均为 `gpt-6.2-sol`，原记录的实际后端修订和账单仍未知。 [批次终态](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/pilot-execution/batch-terminal.json) · [实际逐槽账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/pilot-execution/results.json)

| 臂 | 完成有晋升 | 完成无晋升 | 资源停机 | 基础设施停机 | 调用 | 计入的正式阶段 | subject / analysis / checker 启动 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 5 | 1 | 0 | 263 | 31 | 0 / 0 / 0 |
| B | 2 | 1 | 4 | 1 | 337 | 23 | 3 / 0 / 2 |
| C | 3 | 2 | 3 | 0 | 360 | 25 | 3 / 3 / 1 |

八个 Warehouse 槽的原生记录晋升到 v2，其中 B 臂一槽先晋升再达到调用上限。CVRP 各槽终态 champion 为 v1。CVRP 开放题 `block-0006/B` 已计入三个正式阶段，随后 frozen 配对中 44/48 有效，四对在同一大型案例上两侧均被宿主超时终止。原生停止原因是 `EVALUATION_CHAMPION_EVIDENCE_BLOCKED`。该槽保全已有三阶段和缺证记录。其余槽按既定顺序继续。 [提前停止槽原生汇总](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/campaigns/16-block-0006-B/campaign_summary.json) · [frozen 原始指标](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/campaigns/16-block-0006-B/metrics/03dd505a-9ac1-4de7-86bf-d82151c5a074.json)

公开执行包括六次 subject、三次 analysis 和三次 checker 启动。三次 subject/checker 链完成，另三次 subject 触发输出上限。两次 analysis 完成，一次被中止。载体记录公开文件 255,813,469 字节及 campaign 文件 958,778,186 字节，另有私有源码留存和盲评包。运行与打包进程均正常退出。该批晋升和观察属于试点范围，P7 按正式 P6 的既定候选位置执行。 [实际逐槽账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/pilot-execution/results.json) · [盲包生成终态](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/review-observer-terminal.json)

八个晋升槽的 frozen 实际候选、终态 champion 及私有留存树均逐字节相符，每树 406 个文件。两个未能复制的原候选工作区均来自未晋升槽。1,044 个 Git 导出文件字节一致，运行中另产生了 35 个 Python 字节码缓存文件。C 臂始发 H 无前次 C 材料，随后有 12 个 H 会话看到已发布的 C 材料。两条核过的完整读取分别使 H 避开前次禁止的 import、限定前一轮 Or-opt 证据范围并选择独立 2-opt 检验。 [可核对的读取之一](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/campaigns/02-block-0001-C/llm_traces/20261203T134740001084_hypothesis_research_turn_c98f8603.json) · [另一条读取及正式选择](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/campaigns/18-block-0006-C/llm_traces/20261203T193419926697_hypothesis_research_turn_aecaf540.json)

## 独立双评与样本规划

两位独立 AI 评审均覆盖 24 槽，原件审计逐一通过 277 处引文。19 槽具有共同的精确原件区间，经语义对账支持同一条最早合格判断、证据和下一步。A/B/C 分别为 7、6、6 槽。其余五槽均获得两份支持初评，引用区间不同，按原规则保留未知。原始评审、原始处置和对账后的统计各有独立归档。 [A 初评](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/reviews/actual/initial-a.json) · [B 初评](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/reviews/actual/initial-b.json) · [原件与语义对账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/reviews/actual/review-audit.json)

每项主对比各八个配组。B−A 有两个未知，C−B 有三个未知。可判配组的已知不一致均为零。按已冻结的未知处理和 0.20 半宽要求复算，结果为 `upper_bound_only`，每层 25 个配组，合计 300 槽。对应上限为 36,000 次生成、375 小时、1,200 个正式阶段和累计 250 GiB 公开材料额度。正式样本和存储须在实际启动前冻结。 [样本规划原件](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/reviews/actual/pilot-sample-planning.json) · [正式 P6/P7 启动依赖](../../planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#正式-p6-与-p7-的启动依赖)
