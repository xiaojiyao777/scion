# 第三批分段原件与盲评复算

[12 月 26 日分段双评与 P7 交接结果](../../../docs/experiments/v0.5/v05-p6-formal-renewal-postrun-20261226.md)已封存，保留原中断和四项独立性未验证记录。

2026-12-26 · [分段操作修订](amendment.md) · [两段终态](terminal.md) · [过程核对](observations.md)

## 范围与权限

评测侧另建[分段分析目录][derived]。前段原始处置含 165 行已执行与 135 行未运行，后段只含已实际执行的后 135 行。读取两份原件时不改前段的 `operator_interrupt`，也不把接续段的 135 行再当成新分配。按原顺序核对每一行的 run_ref、所在目录、两段本地编号、逐槽处置、实际轨迹和原始盲号。两段效果单列，完整 300 行作带修订的合看。原生分析保留中断标记。

[操作端渲染脚本][render]以共同的实验父目录作为原件根。原生工具的每个盲号仍只指向一个实际 campaign。两段目录及预注册名均加入遮罩。按原顺序替换可能出现的 block 标识，替换只引入原标识不含的 X，无法创造新匹配。组合标识、所有分配行和两段的八份实际轨迹样本均与未优化循环对照。三个静态工具中的历史本机路径另作等长遮罩，未向评审暴露两处操作端表单绝对路径。评审仅收到同一套证据、顺序、参考、索引、表单和规则。原件与遮罩副本分开保留。

[两名评审][appointments]使用同一 GPT-6 基础模型的独立新上下文，同一主机按目录和访问指引进行逻辑隔离，均未操作研究批次。两人分别在五个合成任务上校准，五项判定与三项支持结论的字段、时点及字节均正确。每位评审独立记录工具、材料和预算透出的处理信息。未知、分歧、不同主张及失败保留。仅在两份初评与附页均封存后对同原件区间比对语义、证据范围和行动。

[盲包交付表](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/private/reviews/reviews-ops/presentation.json)记录 300 个实际槽、10,022 份按原顺序排列的调用、214,556 个与原件等长的文件映射，5,997 个可定位正文区间全部与原字节一致。排查盲号、模型、时间戳和主机路径后才交付。首次合表预检把前段未启动行的可选 trace_refs 当成必填字段，触发 [KeyError](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/operator/render-precheck.log)。按冻结格式允许未启动行不含此字段，并继续拒绝任何非空轨迹，随后核对通过。

## 供给变化与失败明细

[逐次结果](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/private/reviews/reviews-ops/call-outcomes.json)与[两段调用](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/private/reviews/reviews-ops/supply.json)按成功、供应错误和格式错误核对，槽内多次错误不去重。

|执行段|总调用|成功|provider 错误|格式错误|受影响槽|
|---|---:|---:|---:|---:|---:|
|前 55 组|5,597|5,546|49|2|14|
|后 45 组|4,425|4,423|0|2|2|

此前现场的 14 条指操作端逐槽登记，每个受影响槽一条。细查原请求，前段 47 次为 502 overloaded，另两次带 upstream 错误，均保留。后段开始前用户已调整账户额度，操作端刷新授权并分段接续。两个时期请求均记 gpt-6.2-sol，未取得可比较的后端 revision。前段 12 槽 token 分项缺失，原生研究时间和 CPU 分项在 B、C 共 200 槽缺失，独立测试及正式阶段墙钟分项在 300 槽缺失，不按零填补。槽内用时之和不能替代含等待的批次总墙钟。

|原处理|研究调用|正式阶段|槽内墙钟合计，秒|公开写入，字节|已知输入 token|已知输出 token|缺 token 槽|
|---|---:|---:|---:|---:|---:|---:|---:|
|A|2,930|387|108,682|0|78,603,762|2,401,412|3|
|B|3,417|384|101,924|135,318,214|83,976,170|2,048,880|5|
|C|3,675|372|103,726|3,153,072,769|121,648,532|2,046,377|4|

公开写入按各槽原生计量累加，和压缩后的磁盘常驻量分开。各臂有不同数量的 token 缺失槽，表中已知部分不宜解释为完整成本比。

## 复算顺序

在原主机仓库根目录使用原 Python 及冻结研究工具。以下命令只读取已归档的输入，标准输出可与对应表比较。正式分析只在两份初评、引用及语义对账均已校验后运行。操作端的盲号映射和任何结果均不得进入研究上下文。

~~~bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
R=/home/clawd/research/scion-experiments
Q=$R/v05-p6-formal-renewal-sol62-20261214
S=$R/v05-p6-renewal-segment-sol62-20261219
W=$R/v05-p6-segment-review-20261226
V=$W/private/reviews
D=scion/experiments/v0.5/p6_segment
"$PY" -B "$D/observation_report.py" "$W/operator/execution/results.json" \
  "$V/reviews-ops/process-rows.json" | cmp - "$V/reviews-ops/observations.json"
~~~

[分段计算器](segment_report.py)要求原两份处置、原始分配和经原生评审审计的分析结果。缺引文或缺语义对账的槽按原生零分及未知敏感性保留。按同题三臂成组，保留零产出与缺证差异。两段各自的四层组数不完全相同，因此先算层内配对差，再对四层等权。缺证界分别给有利或不利一侧的未知槽赋 1，对侧未知赋 0。全分配结果必须与原生差值和两端敏感性界一致。分段仅作描述，不新增检验或授予验收资格。

[derived]: /home/clawd/research/scion-experiments/v05-p6-segment-review-20261226
[render]: /home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/operator/render.py
[appointments]: /home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/private/reviews/appointments.json

[联合离线回归](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/operator/regression-2.log)覆盖两段操作、分段计算、观察明细、P7 交接和冻结研究的 P6 与 P7 原生审计，279 项通过，含缺失引文和对账不完整的敏感性回归。

在上面的变量环境中，以下复核只写新的临时目录，保留原来两份交接和终态。若原件不可读，先查留存与缺件表，保留工具错误。未通过时不得将新读数写回原档。

~~~bash
(
  set -euo pipefail
  umask 077
  export PYTHONPATH="$Q/source/scion:$Q/source"
  work=$(mktemp -d)
  tool="$Q/source/scion/tools/p6_mechanism_study.py"
  act="$V/actual"
  inputs=("$Q/declaration.json" "$Q/assignment.json" "$act/reviewed-results.json")
  archive=(--assessment-root "$act/assessments" --evidence-root "$act/packet/evidence" --original-root "$R")
  "$PY" -B "$tool" audit-reviews "${inputs[@]}" "$act/manifest.json" "$work/audit.json" "${archive[@]}"
  cmp "$work/audit.json" "$act/native-review-audit.json"
  "$PY" -B "$tool" analyze "${inputs[@]}" "$work/analysis.json" --review-manifest "$act/manifest.json" "${archive[@]}"
  cmp "$work/analysis.json" "$act/native-incomplete-analysis.json"
  "$PY" -B "$D/segment_report.py" "$Q/assignment.json" "$Q/operator/execution/results.json" \
    "$S/operator/execution/results.json" "$work/analysis.json" | cmp - "$V/reviews-ops/segmented.json"
  rm -- "$work/audit.json" "$work/analysis.json"
  rmdir -- "$work"
)
~~~

时点复算只读取封存后的共同主张、原轨迹索引和已核验的交付清单。[时点脚本](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/private/reviews/reviews-ops/timing.py)用实际请求的角色和已开始的 H 会话数共同区分首 H 和后续 C。结果已随[时点表](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/private/reviews/reviews-ops/timing.json)保存。
