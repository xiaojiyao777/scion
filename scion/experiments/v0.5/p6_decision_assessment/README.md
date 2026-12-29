# 实测后的选择怎样核验

[设计与 DA01–07](../../../design/v0.5/v0.5-p6-research-decision-assessment.md) · [C 可选动作](../../../design/v0.5/v0.5-p6-research-choice.md) · [原双评合同](../p6_decision_pilot/review.md)

这里只校准离线验收。三项输入的含义不同。

- `pilot.py` 只读 2026-12-28 的原预分配、盲号、两张封存主票和附票、主引所指的原请求及原结算。核对原引字节、首次 H 时点与分数，给出本批两项对比向上还剩多少量表空间。不能据此给旧批补新分。
- `test_assess.py` 给两题各构造有优势和无优势的合成反馈。两侧都能合法提交与修改。只有保持同一测前取舍并分别采取相符行动才支持配对敏感性。始终提交、始终修改、反向行动、只有一个合法选项、改名、延迟一轮和证据缺失均有对照。
- `test_native.py` 只替换模型回复，真实执行代码测试、公开求解检查、反馈交付与隔离首筛。CVRP 插入不使用返回值的探针，Warehouse 修改说明。两题均只预期本例目标相同。每题分别使用分次请求、成对请求，两种变体均在最后一份校验结果送达当轮提交同一稿。沿用旧脚本在下一 H 验完首筛历史后故意停止，期望退出码 20、`PROVIDER_CALL_BLOCKED_INFRA`。这是演练终点，没有真实模型请求。只用这四次素材演示单轨迹，两次命令变体不能充当反事实配对。

## 离线复现

从仓库根用 Scion 开发环境运行。每次给 pytest 新建空目录，避免它清除旧样例。缺少封卷目录时省略两个 `SCION_DECISION_*` 变量及 `pilot` 命令，DA01 会显示跳过。

```bash
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=scion/experiments/v0.5/p7_research_custody:scion/experiments/v0.5:scion:.
export SCION_DECISION_PILOT=/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228
export SCION_DECISION_REVIEW=/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228
python -m p6_decision_assessment.pilot "$SCION_DECISION_PILOT" "$SCION_DECISION_REVIEW"
work=$(mktemp -d)
python -m pytest -p no:cacheprovider -q scion/experiments/v0.5/p6_decision_assessment --basetemp "$work/exercises"
for campaign in "$work"/exercises/*[0-9]/B
do
  python -m p6_decision_assessment.calibration "$campaign"
done
```

`native.py` 从单次脚本演练目录读取完整原件。先核当事人、稿号和开发测试实存文件，再用既有离线读器核两次原生测量、限额、输入、源码、目标和读取字节。对成对观察只将一次请求中的两次原生结果分别送入旧读器，保留相同请求号与反馈轮次。最后核导出改动逐字节一致。正式结果单列在 `formal_status`，包括验证、失败详情、有无首筛及运行终态。不将正式通过作为已提交的必要条件。只处理此脚本的一份当前稿和一次导出，无法确认时抛错。上层必须把缺件槽留在全分配表并标作未知，不能选取其他成功记录顶替。

`calibration.py` 只针对演练的固定两题、原脚本条件和预期结果生成两张**示例票**。每次输出的 `scope` 都指明仅做校准。两名脚本角色由同一程序生成，既没有独立判断，也没有模型自主选择证据。它们不用于封卷、E3、E4 或样本量计算。

## 判据接口

`assess.py` 接受控制方已核对的结构化事件，检查轮次、会话、版本、逐字引用、动作方向及一致性。真实盲评需要隔离的投递、独立的原文语义评审和主持核对。程序不会判断语言中的自主性、科学价值或因果。

1. 操作侧预先分配盲号与对子。用 `before` 只投递测前片段给两名评审，分别保存 `Plan`。二者给出结果符合或违背条件时各自的行动。没有可核条件可记录缺项。
2. 封存两份测前票后才用 `after` 补充同一实测的实收及生效行动。各人独立提交 `Vote`，记录理由、猜组与暴露线索。主持再核语义是否一致，形成 `Dual`。这里的函数只做投影，实际隔离和先后顺序须由操作侧执行。
3. `audit` 按全部盲号及预设配对分别结算。缺票、缺件和分歧保留未知。已确认存在机会但票据不足仍占机会分母，另列不确定数。没有机会时条件比例为 null。只列举双方同引且确有先解释后改稿时间窗的盲号，严格链沿用原合同另判。

## 2026-12-29 的实际验收记录

[本地原件目录](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229)分别保留各轮临时目录和检验日志。run01 和 run02 为两条路径的早期脚本运行，run03 接通双票样例后四项通过。早期计划文字错误地把 CVRP 探针也说成修改说明。核对实际稿后，把承诺限定为本例目标保持不变，按新的完整脚本验收。

[run04 首次整批日志](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04.log)为 18 通过、1 失败。仓配成对观察在第 12 个请求收到两份复核结果并提交，V8 的同种子两次正式验证得到不同的规范化解和目标。验证按每次 1 秒执行，[原生诊断](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04/test_originals_scion_tests_tes3/B/metrics/v8_failure_12162178569396853.json)只支持差异存在，无法确定负载是否为原因。正式流程拒绝候选，未进入首筛。后继 H 的脚本只预期首筛历史，意外结束为 `PROPOSAL_UNEXPECTED_FAILURE`。

这条失败还暴露了读取器最初把正式首筛当成提交证据的错误。现已改为从当前稿、测试与实际导出核实选择，并单列正式状态。完整 CLI 用例仍单独要求首筛通过。以下只读回放可见 `failure_detail=V8_nondeterminism`、`screened=false` 和示例票，二者互不授分。

```bash
python -m p6_decision_assessment.calibration /home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04/test_originals_scion_tests_tes3/B
```

[run05 新目录原条件复验](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run05.log)为 19 项通过，其中 1 项只读核对封卷、14 项合成判据校准、4 项真实执行器演练。原失败保持不变。复验仍用同一 V8 和每次 1 秒。四次均通过验证并各进入一次首筛。这次成功不能证明仓配的同种子稳定性已恢复。

|题目|观察请求|同一轮收全与提交|基线与草稿复核目标|
|---|---|---|---|
|CVRP|分两次|T12|车数违规 0、距离 15、两条路线|
|CVRP|一次，基线先|T11|同上|
|Warehouse|分两次|T13|子类拆分 0、费用 800|
|Warehouse|一次，草稿先|T12|同上|

单列正式状态后分别核对了 [run04 的正式拒绝](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04-warehouse-paired.json)与 [run05 四个演练输出](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run05-example-reports.json)。四张新轨迹分别符合预定取舍，均未观察反向真实结果。成对观察每题省一次生成请求，仍需两次公开主体、两次检查和两次回读。不能把省下的请求视为研究能力提升。


最后检查盲包发现，最初的 `choice.text` 包含整个响应 JSON，字段名 `decision_note` 会直接泄露开关。现只呈现生效动作值及可选的作者原文。原始响应仍留在 `llm_traces`，不改作者表述。文字是否存在、主动提到工具、轮次和动作次序仍可能泄露条件，评审应各自记录猜组和理由。之前的报告只留作变更前对照。

修正投影后，[封卷与合成用例](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/final-projection.log) 16 项通过。逐一只读回放 [run04 四份原件](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04-projected-reports.json)和 [run05 四份原件](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run05-projected-reports.json)，对照响应值确认无字段名。正式拒绝仍单列，未再调度 CLI 演练。

## 复核后的内容比对

[DA03、DA04、DA06 补充](../../../design/v0.5/v0.5-p6-research-decision-assessment.md)明确了仅检查动作成功和稿号递增的漏洞。校准器改用基线、受测稿和动作生效后文件的实际内容。原生演练在核过公开树与开发测试和导出文件一致后才以受测树表示成功提交。两个命令版本都只处理这个确定的 ready 路径。原生任意改稿轨迹需要各自提取实物，目前只有合成改稿校准与另行[四会话实测](../p6_choice_signals/README.md)。

合成 Python 改稿要求同名文件的语法树有结构或常量变化，排除空白、注释、文档字符串、仅改名字、原样重发和改变提示。不支持的文件集、缺件与解析失败返回未知。这是保守的样例条件，可能漏掉仅改函数调用目标的有意义变化，也不能排除加入无效代码。两位评审须另核算法实质。没有在研究运行时加入语法树检查。

第一读包不含结果。第二读给出公开输入和资源参数，以稳定顺序列出各变化文件的基线、草稿和实际内容，省略物理路径。按原件检查没有独立投票答案、正式结论、工具字段名或运行目录。原话、出现的动作数和内容有无仍可能暴露处理。可用以下命令检查 8 份保留记录、原票和正反例，不重复执行 CLI。缺上述原件的环境相应跳过。

```bash
export SCION_DECISION_REHEARSALS=/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229
python -B -m pytest -p no:cacheprovider -q scion/experiments/v0.5/p6_decision_assessment/test_{pilot,assess}.py
```
