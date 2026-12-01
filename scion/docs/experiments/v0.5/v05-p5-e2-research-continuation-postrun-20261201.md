# P5 持续研究八槽运行结果

2026-12-01。八个槽位均按预定顺序实际启动并结算。两类问题的开放槽都未发起公开观察，两位独立评审均未发现由实测引起的解释修正和下一行动改变。**本批 E2 未获支持。** [预注册](v05-p5-e2-research-continuation-20261201.md) · [逐槽账](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/execution/results.json)

## 实际资源和处置

| 槽位 | 物理调用 | 正式阶段 | 原生终止原因 |
|---|---:|---:|---|
| CVRP 01 | 24 | 0 | 主动结束研究 |
| Warehouse 01 | 24 | 0 | 主动结束研究 |
| CVRP 02 | 36 | 1 | 正式阶段额度到达 |
| Warehouse 02 | 48 | 0 | 调用额度耗尽 |
| CVRP 03 | 38 | 1 | 正式阶段额度到达 |
| Warehouse 03 | 46 | 1 | 正式阶段额度到达 |
| CVRP 开放 | 116 | 3 | 正式阶段额度到达 |
| Warehouse 开放 | 192 | 1 | 调用额度耗尽 |

全批用去 524 次生成、4,640.390 秒外层时钟和 7 个正式阶段。523 次响应成功。余下一次为 Warehouse 开放槽的 `LLMProviderError`，沿原路由保留。独立生成端点预检另记零生成。全部 524 份 trace 与原生预算计数对上，所有终态的 champion 仍是 v1。正式评价和已导出的 H/C 均留原件。真实响应报告的使用量为 10,979,962 输入、72,849 输出、17,802 reasoning、84,224 cache tokens。权威账单和后端具体模型修订不可取得。实占 campaign 文件约 309 MB，公开材料约 103 MB。[批次时钟](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/execution/batch-clock.json) · [原生汇总](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/execution/batch-terminal.json)

## 实测与研究行动

- CVRP 01 发起一次 `subject_run`。子进程因 65,536 字节输出上限受限，未打开 checker。Warehouse 01 的一次 `analysis` 完成。这两槽均在零正式额度下主动结束。[CVRP 执行记录](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/runs/cvrp-01/public_research/observation-000001/record.json) · [Warehouse 执行记录](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/runs/warehouse-01/public_research/observation-000001/record.json)
- 两开放槽共用 308 次调用，其中 236 次为源码读取或搜索，约占 77%。逐份检查 308 个原始请求，均包含 `observe` 工具选项、开启的观察配置和大于零的剩余观察动作数。两槽全程均无 `observe` 请求。CVRP 完成三次 screening，Warehouse 完成一次 screening。逐格结果、正式过程和公开观测各有原始记录。[CVRP 原生摘要](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/runs/open-cvrp/campaign_summary.json) · [Warehouse 原生摘要](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/runs/open-warehouse/campaign_summary.json)

独立证据副本保存 7,115 份文件及可回查的原件字节映射。首次打包的短凭据字符串筛查将版本内普通 shell 命令判为匹配，原件逐字节核对及上下文检查确认是误检。修正只作用于评测副本的筛查，首份部分副本和打包失败记录留档。两位评审使用修正后同一份副本及冻结 rubric。[第一次打包处置](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/review-packet-terminal.json) · [原件路径映射](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/review/original-paths.json)

## 独立双评和 E2 判断

两位 AI 评审在独立上下文提交同一规则的初评。模型及代理类型标签被遮盖，任务、工具、额度及运行终态可见。核对了 A 的 245 处和 B 的 227 处原件引用。A 的 30 处引文起初跨越遮盖区域。保留初稿，评审 A 在独立上下文只修正引文范围和摘录，加工前后的评审判断、理由和引文文件均一致。适用且已评分的 36 项评分完全一致，另有四项同为不适用。[A 初评](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/review/initial-a.json) · [A 引文修订](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/review/initial-a-citations-corrected.json) · [B 初评](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/review/initial-b.json) · [原件对账](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/review/comparison.json)

- **诊断。** 六题的解释与范围判断均获支持，覆盖错误参考、反例和条件迁移。两次 01 的公开执行支持各自在有限范围内的诊断过程。
- **材料延续。** 两条 01→03 导入与 Warehouse 开放槽第二次 H 获双方支持。评审对同一次 H 使用了不同写法，且同一原件中截取的引文长度有差异，机械工具按完全相等规则计零个锚。补充复核确认三个支持评分各指向同一实际 H、同一 H 导出响应和重叠原始字节。两条导入重新核对旧结论的适用条件，Warehouse 第二次 H 读取旧草稿后修正了提案路径。[补充原件核对](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/review/continuity-overlapping-witnesses.json)
- **开放调查与解释修正。** 两份初评均未见完整求解器的自主公开实测、由新测量引起的解释修正及后续实际行动。现有开放槽的工具选择将缺口定位在发起首个有区分力的实验之前。两次有依据且被 host 接受的 `conclude_research` 均发生在正式额度为零时。有正式选择权的无候选结论仍待见证。

同批 E2 通过条件未满足。本批八行均已结案，历史轨迹保留各自适用范围。原始 H 请求在系统层要求产生改进假设，在用户层加入持续调查和可选观察。下一步检验的是，在工具和资源相同的条件下，调查职责表述是否改变首次有区分力的实验何时发生。对照草案已经独立复核。正式 P6 继续受原 E2 准入和真实试点数据约束。[E2 条款](../../../design/v0.5/v0.5-p5-e2-completion.md#4-评审接口和通过条件) · [调查职责对照草案](../../../design/v0.5/v0.5-p5-investigation-role-design.md)

## P6 交接

P6 试点在 P5 八行处置齐全、同根进程退出后接续启动。先记录独立零生成验证，真实首槽为 `block-0001/B`，首个模型调用成功返回。沿用冻结的 24 槽与预算。[P6 实际交接](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/p6-live-handoff-audit-20261201.json) · [P6 首个真实请求](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/pilot-native-generation-observed-20261201.json)
