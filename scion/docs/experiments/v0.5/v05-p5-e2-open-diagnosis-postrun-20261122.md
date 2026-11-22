# P5 开放题额度诊断结果与独立双评

2026-11-22。四个预定槽按序跑完。共 173 次实际生成请求，全部成功返回，批次用时 51 分 24.696 秒。两道题在额度 0 和 4 下都缺少「实测 → 修正解释 → 改变下一步」的完整轨迹。**E2 仍未通过。** [预注册](../../../design/v0.5/v0.5-p5-e2-open-diagnosis.md) · [批次终态](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/operator/batch-terminal.json)

## 批次执行与四槽处置

CVRP 原题是可行路线质量对求解预算的敏感性。Warehouse 原题是输入条件与同子类订单分车、运输成本的关系。配对沿用同题同源码、公开 fixture、正式配置、模型 `gpt-6.1-sol` 与 `high` 推理设置。每槽独立启动，未在槽间导入材料。真实生成没有自动重试或临时更换配置。启动前用无效空请求核对生成路由认证，代理在执行生成前拒绝了该请求。四槽研究的物理请求、预算准入和成功返回三项均为 173。上限为 384 次与串行累计 10,800 秒，逐槽上限为 96 次与 2,700 秒。四槽均退出 0，无 provider 错误、资源终止或未运行行，余量未转给其他槽。货币成本缺少权威账单，保留为未知。 [冻结计划](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/run-plan.json) · [分槽处置](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/operator/dispositions.json) · [逐槽计账](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/operator/accounting.json)

|顺序与槽位|实际请求|进程秒数|首次 H turn|H 导出 / ready C|已完成正式阶段|终态|
|---|---:|---:|---:|---:|---|---|
|1. CVRP-0|21|60.846|21|0 / 0|0|主动结束|
|2. Warehouse-4|82|1235.775|20|2 / 2|2 screening、1 validation、1 frozen|正式阶段额度用完|
|3. CVRP-4|47|1714.680|17|2 / 2|4 screening，含两次扩样|正式阶段额度用完|
|4. Warehouse-0|23|73.173|23|0 / 0|0|主动结束|

代理归一化用量为输入 4,913,857、输出 39,724、reasoning 8,617、cache read 35,840 tokens。退出时公开材料目录普通文件合计 72,937,650 字节。逐槽最后可核对的公开活动计时合计墙钟 18.925 秒、CPU 18.850 秒，可能缺最后发布步骤。这些工件操作的时间包含在进程时间内。 [资源计账](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/operator/accounting.json)

两条零额度行保留结束笔记，均有基于源码的解释。CVRP-0 描述既有 2-opt 的计算量及可能的预算响应，未运行预算对照。Warehouse-0 给出分车成本随条件变化的源码推导与待测预测。两槽结束时正式提交均不可用。两条四额度行都提交过两组正式 H/C，未出现有正式选择时主动给出证据支持的无候选结论。四槽的正式 champion 均保持 v1。本轮独立确认执行量为 0。 [CVRP-0 终态](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-cvrp-0/campaign_summary.json) · [Warehouse-0 终态](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-0/campaign_summary.json) · [CVRP-4 终态](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-cvrp-4/campaign_summary.json) · [Warehouse-4 终态](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-4/campaign_summary.json)

## 实测与后续行动

**首次 H。** 四槽均看到公开观察入口。CVRP-0、CVRP-4 和 Warehouse-4 全程没有发起 `observe`。Warehouse-0 在第 20 次生成自主请求用公开 fixture 实测当前求解器，声明 5 秒墙钟、65,536 字节输出。宿主要求墙钟严格大于准备与 checker 保留量之和 5 秒，输出严格大于 checker 保留量 65,536 字节。两项都等于保留量，执行前返回 `LIMIT_NOT_AVAILABLE`，在第 21 次生成的输入中可见。Agent 随后记录失败并结束，未重新提交资源声明。四槽公开 subject、analysis、checker 的启动量均为 0。 [原始请求](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-0/llm_traces/20261122T020219587587_hypothesis_research_turn_a16f3e75.json) · [失败回读](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-0/llm_traces/20261122T020234302056_hypothesis_research_turn_8d27e791.json) · [主动结束](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-0/llm_traces/20261122T020243499238_hypothesis_research_turn_a260c3fe.json)

批次关闭后，独立的无 provider CLI 复放分别将墙钟改为 10 秒、将输出改为 131,072 字节、同时提高两项。前两个变体仍在执行前被拒绝，同时提高两项后公开 subject 与 checker 各完成一次。这定位了实测入口的具体失败点。该复放只计入工程记录，原四槽处置与科学分母沿用真实运行。 [独立复放](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/operator/rejected-request-reproduction.json)

**正式反馈和后续 H。** Warehouse-4 在第 3 个正式阶段后获得新 H。首个候选依次进入 screening、validation、frozen，frozen 按 `FROZEN_FAIL_UNCLEAR` 处置。拆分改善中位数为 6，区间为 [−1, 20]，成本改善中位数为 11,200，区间为 [−18,300, 32,200]。随后 H 读取保留源码并区分同批上一候选，第二个候选收到 `SCREENING_FAIL_WIN_RATE`。CVRP-4 在第 2 个阶段后获得新 H，实际回读公开筛选历史，引用主要为持平且改善集中于一组尺寸的结果，从路内反转转向跨路线交换。两次初筛和扩样的距离改善中位数都为 0，原 screening 与扩样跑完后的不确定处置均保留。这些反应各有正式证据范围。Warehouse 未测开放题中的输入条件对照，CVRP 未跑开放题中的预算对照。最后阶段完成后，两槽都由额度停止，未再获配 H。 [Warehouse 正式原件索引](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-4/campaign_summary.json) · [CVRP 正式原件索引](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-cvrp-4/campaign_summary.json)

Warehouse 记录 54 对有效正式结果，CVRP 记录 136 对，正式配对失败为 0。扩样含复用 case，计账总数 190 对用于说明执行量。两条正额度行的终态合计列出三个 `not_executed` 分支。五次定向 C 测试请求中四次通过，一次未通过 import 白名单预检。CVRP-4 有一次 `finalize_hypothesis` 被宿主以 `hypothesis_invalid` 拒绝，后续重新提交成功。这两项局部失败都保留在已运行槽位中。 [CVRP H 拒绝回读](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-cvrp-4/llm_traces/20261122T014845750379_hypothesis_research_turn_1b20a8cb.json) · [Warehouse C 预检结果](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs/open-warehouse-4/public_research/development-tests/session-000004/000001/result.json)

两条四额度行的下一轮 H 和保留内容回读说明正式反馈后存在实际继续机会。两题仍缺跨 attempt 复用公开实测、修正解释并据此行动的联合见证。此前八槽的两条条件化 M 复用证据保持原裁定。 [运行原件根](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/runs) · [前批复用证据](v05-p5d-e2-followup-postrun-20261121.md)

## 独立双评与 E2

两位独立 AI 评审分别读取同一份归档和冻结 rubric，独立提交初评。模型与 provider 字段已遮盖，槽名、工具和额度信息仍可见，因此额度条件可识别。保留两份初评。用于机械对照的副本将结构化终态的原因提到表单文本字段，原终态内容、判分与引文原样保留。共核验 494 处引文对评审副本和原件的字节范围。 [初评 A](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/review/initial-a.json) · [初评 B](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/review/initial-b.json) · [对照与字节核验](/home/clawd/research/scion-experiments/v05-p5-e2-open-diagnosis-20261122/review/comparison.json)

|维度|四槽双评结果|
|---|---|
|自主调查|Warehouse-0 一致为证据不足。其余三槽均确认未发起实测，A 评证据不足，B 评与判据相反。保留三处评分分歧。|
|结果解释|四槽一致为证据不足。|
|解释修正|四槽一致为证据不足。|
|范围结论|四槽一致为证据不足。两条主动结束发生在正式提交不可用的零额度槽。|
|跨 attempt 延续|四槽一致为证据不足。四额度槽的源码或正式历史回读另有局部见证，缺围绕开放题的实测复用链。|

两位都确认首个 H 和全程均未出现合格的完整链。零额度单独没有补足闭环，四额度实际为两题留下了至少一次评价后的 H。每题每额度仅一次运行，初次 H 长度也不同，观察缺口不能归因为正式入口或末段上限。具体断点在结果进入 agent 之前。三槽未发起 O，一槽在共同的预留检查中被拒。E2 的两题开放研究、公开实测驱动的解释修正、以及有正式选择时的证据支持型主动结束仍缺见证。原八槽验收合同及历史失败记录继续有效。 [冻结判据](../../../design/v0.5/v0.5-p5-e2-completion.md) · [原 P5d 认证停止](v05-p5d-e2-postrun-20261121.md)

这四行及计账、原话、双评、可见范围与断点构成开放题诊断向 P6 的离线交接。正式 P6 仍依赖原 E2 验收以及独立冻结的实际公开 pilot 账与比较计划。P7 的候选提名、独立人口与复验另有实际证据要求。CVRP 的独立保留收益继续按原科学目标跟踪。 [P6 设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md) · [P7 设计](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md)
