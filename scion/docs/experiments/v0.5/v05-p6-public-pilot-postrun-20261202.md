# P6 公开试点运行结果

2026-12-02。`dd347498` 上的 24 个槽位按冻结顺序全部启动并结算。两份盲评均已归档。主评分有 8 槽获得共同支持，16 槽在敏感性分析中仍未知。试点给出正式预算的保守规划上界，E2 能力验收与 E3 效果推断仍待完成。[冻结与启动记录](v05-p6-public-pilot-freeze-20261122.md) · [批次原生终态](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/pilot-execution/batch-terminal.json)

## 执行与资源

北京时间 12 月 1 日 21:41:29 首槽启动，12 月 2 日 05:05:17 批次结算，外层历时 26,627.10 秒。槽内墙钟共 26,617.20 秒。合计 1,667 次物理生成调用、62 个正式阶段，其中 49 个 screening、8 个 validation 和 5 个 frozen。逐槽调用数与 trace 数一致，保留 17 条 `LLMProviderError` 记录。预算为 2,880 次调用、108,000 秒和 96 个正式阶段。全部槽位均有原生处置，`not_run` 为 0，共享停批原因为空。[批次时钟](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/pilot-execution/batch-clock.json) · [逐槽账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/pilot-execution/results.json)

| 臂 | 槽位 | 调用 | 正式阶段 | 达到调用上限 | 完成四阶段且无晋升 | 完成四阶段且有晋升 |
|---|---:|---:|---:|---:|---:|---:|
| A | 8 | 483 | 21 | 3 | 4 | 1 |
| B | 8 | 549 | 21 | 4 | 4 | 0 |
| C | 8 | 635 | 20 | 4 | 3 | 1 |
| 合计 | 24 | 1,667 | 62 | 11 | 11 | 2 |

表中三类处置对应 `resource_stop`、`no_candidate`、`completed`。Warehouse `0007/C`、`0008/A` 和 `0008/B` 均有原生 `promote` Decision，并保留终态 champion v2。`0008/B` 晋升后达到调用上限，处置为 `resource_stop`。独立确认次数为 0。[0007/C 原生摘要](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/19-block-0007-C/campaign_summary.json) · [0008/A 原生摘要](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/24-block-0008-A/campaign_summary.json) · [0008/B 原生摘要](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/22-block-0008-B/campaign_summary.json)

公开执行计账为 0 次 subject、1 次 analysis、0 次 checker。唯一一次 `observe` 出现在 CVRP 开放题 `0005/C` 的 C 会话，`analysis` 完成。该槽的后续 H 还读取了已发布的保留源码，并在下一条请求中收到全部 13,928 字节，随后在假设前笔记中引用这份源码。这提供了一条实际可读的跨 attempt 材料机会。完整公开 solver 测量与独立校验链在本批未见。[分析执行记录](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/14-block-0005-C/public_research/observation-000001/record.json) · [后续 H 收到的源码](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/14-block-0005-C/llm_traces/20261201T175524284767_hypothesis_research_turn_020c28e8.json) · [后续 H 笔记](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/14-block-0005-C/llm_traces/20261201T175557063177_hypothesis_research_turn_f724b8d6.json)

Token 使用量覆盖 18 槽，另外 6 槽维持未知。全部槽位的调用、外层时间、正式阶段、公开动作计数和存储有账。单独的 development test 和正式阶段墙钟均未完整取得。账单与实际后端模型修订仍未知。[资源与缺失项](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/pilot-sample-planning.json)

## 双盲评和原件核对

两位独立 AI 评审分别保存初评，覆盖同一批 24 个实际启动槽位。48 条评审的 239 处引文均通过原件字节核验。臂、提供方标签和运行顺序在评审包中遮盖，题目、证据和可用工具仍可见，工具差异可能透露分组。[A 初评](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/initial-a.json) · [B 初评](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/initial-b.json) · [原件核验](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/review-audit.json)

- 8 槽为 `jointly_supported`，A/B/C 分别为 3/3/2。两位评审支持同一原始文件和同一字节区间。
- 15 槽为 `different_supported_claims`。两份总体评级均为支持，两位评审选中同一份 H 轨迹中的不同字节范围。4 槽范围重叠，11 槽范围不相交。以 `0005/B` 为例，两条引文来自同一 H 的不同字段，评审理由都指向长路线的 2-opt 重新计分开销。原规则仍按精确 `claim_ref` 计分，15 槽的主评分均为 0，敏感性取值保留未知。[逐槽初评对账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/reviewed-results.json)
- `0001/A` 为 `reviews_disagree`，两份评级分别为 `not_supported` 与 `insufficient`。该槽调用封顶，主评分为 0，敏感性取值保留未知。[主评分与敏感性账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/pilot-sample-planning.json)

## 配组与规划上界

B−A 对应当次公开研究能力及其随附材料与 C 问题投影的组合差异，C−B 对应额外的跨 attempt 材料可见性。两项对比各有 8 个配组，各 2 组可判且无已知无符号不一致，6 组仍未知。每项对比在 CVRP 和 Warehouse 的诊断层各有 1 组未知，两个开放层各有 2 组未知。保守规划将未知按不一致计入，得到 `upper_bound_only` 的每层 31 个重复。两项规划半宽均为 0.19821，对应 372 个 campaign、44,640 次生成调用、465 小时外层墙钟和 1,488 个正式阶段的预算上界。经费可行性尚未评定。正式矩阵仍须满足原 E2 准入条件、明确独立的正式配置和获批资源。[冻结对照及规划规则](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md) · [只读样本规划](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/reviews/actual/pilot-sample-planning.json)
