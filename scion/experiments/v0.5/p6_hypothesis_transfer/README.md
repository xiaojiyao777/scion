# P6 公开 pilot 的 H 到 C 首次交接

2026-12-29 北京时间 · [冻结设计](../p6_decision_pilot/README.md) · [终态与双评](../../../docs/experiments/v0.5/v05-p6-decision-pilot-postrun-20261228.md) · [完整评审报告](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/final-report.md)

## 要核实的机制

H 在提交时已经写下可观察的预测和反证条件。实际获批后的第一个 C 请求是否包含了这些表述？若 C 能看到问题和预期，能否据此认定它也继承了 H 具体的判别条件？先逐次核对可见内容。事后分析员知道的 H 判断不能代入 C 的选择。

[运行源码](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/source/scion/scion)对应 `898784a8`。沿 [H 依据](../../../scion/proposal/hypothesis_research_basis.py)、[交接选择](../../../scion/proposal/hypothesis_research_session.py)、[获批字段投影](../../../scion/proposal/context_manager/manager.py)、[普通 C 请求](../../../scion/proposal/code_research_session.py)和[公开材料投影](../../../scion/observation/session.py)追踪。首轮清点采用实际原件，后续脚本复算须遵守下列口径。

|首个 C 请求可见内容|A|B|C 臂|全体|
|---|---:|---:|---:|---:|
|获批 H 与 expected_effect|17|20|16|53|
|有独立持续题干 current_question|0|20|16|36|
|H 的 observable_prediction 完整原文|0|0|0|0|
|H 的 falsification_condition 完整原文|0|0|0|0|
|交接材料索引非空|0|1|0|1|

计数单位是一次成功发到 C 的获批 H。24 个槽共产生 62 次 finalize_hypothesis 响应，53 次实际进入代码研究，其中 48 次正式送筛，5 次在 C 终选放弃。9 次没有转交的响应保留，不能拿它们作 C 已知的预测。两次 H 阶段额度耗尽也没有新增获配 C。H 在这 53 次提交时均有持续题干。各臂 H/C 会话次数不同，不能把次数当作独立样本。

- 唯一非空交接是槽 10 第 12 次请求由 H 选择一次公开观测，第 13 次请求 C 获得观测、请求和检查三份引用。仅能证明可读。参见[已封卷核验](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/final-report.md)对后续实际回读与同条件对照的区分。
- 槽 20 第 13 次请求中，H 把局部行为、可达性和相同预算下完整求解器的净收益分开，说明了什么结果会削弱各项判断。第 14 次请求的 C 仍有机制方向及同预算目标。不能因为找不到两个字段全文便推断没有任何语义重合。相反，获批字段中保留某段原文也不能证明 C 采纳、验证或推翻了它。
- 这个分离使 C 能针对已批准实现选择局部开发测试，而没有独立的、原样传入的 H 测前判据。该观察能解释一种可能路径，不能断言导致了立即 ready。只有当初始条件相同、仅改变所考察的交接变量时，才可进一步考察因果关系。B−A 比较同时改变公开工具、C 的题干与资源状态可见度，已有结果只限这组整体处理。公开材料选择、收到内容、采纳与改变行动须单列。

## V3 边界

依 [V3 的 §4、5、11、14、15 及公开研究扩展](../../../design/scion-architecture-v3.md)与[直接运行补充](../../../design/scion-architecture-v3-v0.4-direct-runtime-addendum.md)，C 的获批假设和完整编辑基线有独立用途。H 的研究依据还含历史引用、未选方案与个人判断，不得整体转给 C。H 可自行公开本会话判断、选择合法材料及有权交接的同条件观测。未选择的内容、原始正式历史、验证或冻结集细节均不得随之传出。C 不得浏览历史、绕过反例否决或替换已获批 H。分析只在终态离线进行，不改变旧票、运行上下文、预算、ready、科学评价或正式规模。

## 复算与失败用例

1. 仅支持本轮冻结的正式目标、单候选、零重试、完整处置与成功轨迹。先按[原终态函数](../p6_decision_pilot/review_packet.py)查所有 24 行，按原分配、各槽原始 trace 序与调用账核对。拒绝活动槽、缺件、跨槽路径、符号链接和不支持的运行形态。失败时抛错，禁止将缺件报作零交接。不得执行任何研究脚本或改写原件。
2. 每槽以 turn_index 为 0 的普通 C 作为首次派发。前一条必须为本槽成功的 H finalize。逐条核对原生 campaign_summary.steps 中有实际获批 H 的步骤，包括 C 主动放弃；跳过没有新 H 的扩筛、验证、冻结和没有进入 C 的停止。必须与对应 H 文本、目标、动作和所选研究依据一致，允许历史审核元数据；C 必须收到实际获批字段，系统块需与结构化投影一致。拒绝跨轮拼接、未获批的 H、缺首轮、同槽调换和缺少批准依据。
3. 对 H 题干、C 获批字段和用户数据区分别检查原始渲染。按 JSON 解码后的字符串逐字段寻找两个完整 H 表述，保留标点、引号、Unicode 与换行。不得跨字段拼接、模糊对齐、用索引代替正文，或把 C 后来生成的内容计入首请求。脚本只报字面覆盖，反例应包括保留原意但换写、原文出现在 expected_effect 和渲染与记录不一致。
4. 交接选择与 C 引用核对原始来源和文件内容，单独统计未转交的 H。必须能识别失配、缺失、额外引用和错误作用域。脚本输出按臂汇总和逐次定位，不输出研究文本。正式输入不加入评审提示，不把原件复制到仓库。

## 只读复算

在仓库根执行。脚本仅向标准输出写 JSON，按槽列出 H 与 C 的一基请求序号、原生步骤序号、逐项布尔值、字符串长度与交接文件数。统计对象是首个 C 请求的 structured_context，原文查找覆盖其中的全部字符串值。对获批 H 与公开用户数据还原实际 JSON 渲染并核对。可执行路径和提示的判断仅适用于本批。脚本不读 SQLite，不执行材料内代码，不请求生成服务。

```bash
export PYTHONPATH=scion/experiments/v0.5:scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
ROOT=/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228
"$PY" -B -m p6_hypothesis_transfer.audit "$ROOT"
"$PY" -B -m pytest -q -p no:cacheprovider scion/experiments/v0.5/p6_hypothesis_transfer
```

[脚本](audit.py)复核得 A、B、C 三臂依次有 18、25、19 次 H 提交，其中 17、20、16 次进入 C，和首轮清点一致。观测预测与反证条件全文的中位长度分别为 691、536 字符。唯一一组三份交接副本均与当时 H 的原文件相同。对[用例](test_audit.py)的本地验证共 25 项通过，包含 24 项合成正反例与 1 项真实封存复算。没有本机原件时最后一项跳过，不能据此声称实际交接已复核。
