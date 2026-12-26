# P6 第二次判断的离线验收与证据校准

2026-12-26 北京时间 · [设计与 L01–L11](../../../design/v0.5/v0.5-p6-research-loop.md) · [结果交付](v05-p6-result-delivery-offline-20261226.md) · [材料延续](v05-p6-continuity-offline-20261226.md) · [P7 隔离](v05-p7-prospective-offline-20261226.md)

**这次解决了三种证据混淆。** 后台算出了什么，哪一轮请求真的收到了什么，研究者此后改变了什么，现在能分开核对。工具仅供离线评测。本次只对四段已曝光材料做了两人独立校准，没有新的真实模型研究、全批重评或确认，不更改[第三批的原始评分和执行中断](v05-p6-formal-renewal-postrun-20261226.md)。

## 先看原件

[定点复算程序](../../../experiments/v0.5/p6_research_loop/replay.py)按合并分配表取原目录。序号为槽内原始派发顺序，从 1 开始，含失败。各槽的实测、反馈和行动在各自会话里定位。旧条件只用于校准工具。

|原轨迹|核到的原件|允许的判断|
|---|---|---|
|第三批 28，55 次请求|第 9 次主体结果截断，缺有效 checker|原实测不完整。另做的新隔离重测不能替原条目补证|
|第三批 64，38 次|同一 C 第 35、37 次按相同输入、求解设置、预留、进程限额实测 base 和稿件 1。按原编辑还原整个树成功。两侧均为 0 拆分、800 成本。第 36 次仅读公开请求，38 直接 ready|可比较的零收益。决定前两侧 checker 实收均为空。开回读选项的七轮脚本另报|
|第三批 117，60 次|第 7 次主体有结果，原 H 无 checker 正文交付。后续 H 在第 52 次实收旧 subject.result，可回到原观察和关联输入|支持旧输出交付。不证明旧 H 已读目标或新 H 采用其解释|
|第三批 125，58 次|第 8 和 19 次同版本观察，16 和 22 实收两份 checker，目标均为 (0, 800)。内部均为 seed 7、3 秒和 200 轮，外层墙钟分别 10、8 秒，实际主体 5、3 秒|支持相同版本的两次交付。严格等预算比较拒绝，不能从两次相同目标推断改判|
|第三批 174，62 次|早期 C 第 28 次实际放弃，后续 H 第 33 次收到会话 2 的 1,823 字节旧笔记，第 34 次提交的 H 与第 35 次 C 实收一致|第 34 次在提交中解释旧限制并替换方案，得到两评共同支持。本 H 未实测，不能接上上一 C 的结果|
|[原 E2 Warehouse 开放槽](v05-p5-e2-role-completion-postrun-20261203.md)，60 次|同一 H 第 37 次写下固定输入、改变 seed 的设想。41、43 实跑，50、51 读完两次 9,900 的原件。51 改看初始分组与订单顺序，55 确实跑了顺序变体，58 读到 6,600，60 有原生主动结束|能定位原双评共同认可的研究过程。这里只重放事件。两 seed 持平没有证明随机性无关，变序后成本变化也没有证明算法改进|

两个容易漏掉的区别值得保留。原 E2 的第 51 次在收到最后一份结果的同一轮写下修正，因果时序成立。第 55 次才是进一步的实跑，如果仅写下一步计划，改判与行动项不成立。原 64 的结果与无收益一致，但该 C 当时没有收到完整比较。即使有另一次相同脚本回放，原 C 的实际决策依据仍缺失。

## 两名评审的独立校准

**实测促使研究者提出新问题，可以具有研究价值，即使原先没有押定一个方向。** 只数预测被推翻会漏掉这种进展。只数执行次数、计划或提交又会高估进展。此次给两名互不共享上下文的评审提供四段已曝光的完整单会话行为，均为 Warehouse。初评去掉批次、旧评分、模型名及分组。各自交卷后，才另给原件来源、求解预算、实收轮次和处置复核。两人复核后均保留原四项初评。

|代号与来源|两人一致认定的事实|严格项为何不成立|
|---|---|---|
|K，125 的首 H|16、22 确有检查。按原问题自行配对调换包装，23 明示等价条件|此前没有表达会被推翻的具体预期。旧源码不等于旧结论|
|L，174 的后续 H|33 收到旧 C 的失败笔记。34 说明旧方案要求直接调用 oracle 而无法提交，改为在同组内构造分装，保留已有的 VNS 终检。进入 C|有实质继承，说明和决策都在第 34 次。没有独立的测前判断与后续实测，不计先判断再行动的见证|
|M，原 E2 开放题后续 H|第 51 次提出新实验，55 实测，58 实收。用原件复核第 41、55 次输入只交换中间两张订单，seed、求解配置、运行限额及执行树一致|37 预先解释两种结果各能说明什么，没有预测改变 seed 就会有不同成本。后来的跟进实验成立，严格的原预测被推翻没有成立|
|N，64 的 C|33 改稿、34 做开发测试，35、37 真正跑过两侧。38 直接 ready，随后原生处置为 continue_explore|审计能看到两份目标，C 在决定前未收到。开发断言或 ready 不补实收|

两位评审分别认定 L 有继承，M 有实测后自发改变研究问题并检验。四段均未共同确认“明确预期受反证、修正解释、再改变行动”，联合链也没有成立。**L 和 M 不能合并成一个成功样本。** 原 E2 的开放研究标准允许研究者借实验逐步辨别竞争解释，原 E2 结论不变。追加区分“提出新实验”和“同一步提交中解释继承”是在初评之后，属于诊断，不是预先注册的效果检验。

[初评 A](/home/clawd/research/scion-experiments/v05-p6-loop-calibration-20261226/private/first-a.md)和[初评 B](/home/clawd/research/scion-experiments/v05-p6-loop-calibration-20261226/private/first-b.md)均指出旧目录、长会话、角色和动作能够提示条件。两名 AI 评审独立上下文不能消除共同模型偏差。[复核 A](/home/clawd/research/scion-experiments/v05-p6-loop-calibration-20261226/private/source-a.md)和[复核 B](/home/clawd/research/scion-experiments/v05-p6-loop-calibration-20261226/private/source-b.md)使用相同的公开来源复核视图。评语由主持者按各自返回的原文保存。材料由[提取程序](../../../experiments/v0.5/p6_research_loop/calibrate.py)生成，未提供每份源码和每个工具的全部正文。该选择性、单问题校准不估计总体比例、跨题迁移或真实处理效应。

## 工具与验收

- [原件读取](../../../tools/p6_loop_evidence.py)只读原生轨迹。核对 H/C、上下文、工具历史增量、实际用户数据块、可见引用和原字节。同一个引用随轮次改变来源会被拒绝。只在成功接收请求中累计同会话页。多次回显不产生新实收，末页到达时若前段有洞仍未完成。
- [见证和双评对账](../../../tools/p6_research_loop.py)核对原响应引文、已接受的笔记或改稿、公开执行、独立检查、测前条件、预算和后续行动。C 按原生 typed edit 在内存中还原各项改动，与实测树逐文件比较，不执行源码。H 的历史材料须回到原作用域，按原索引逐层核对实际依赖，历史输出另查父观察。fresh import 须提供分配时另存的材料库。
- [55 项合成测试](../../../scion/tests/test_p6_research_loop.py)通过。L01–L05 覆盖时序、跨角色、反向补证、片段、错误版本、假同预算和无收益。L06 覆盖缺件、导入、旧引用变更、同长度换单和迟到反馈。L07–L08 覆盖全分配、不同评语、相同引文但解释不一致、各项分别成立却接不成一条链，及 CLI 输入保持原样。两题标签用于同一结构的合成测试，实际两题执行见上方两份专项报告。L09 为上表原件回放，L10 为相关回归。L11 校准后又覆盖同一步交接和新问题实测，拒绝错误引文、迟到或缺失的交付、完全相同的重复条件。
- 交叉复核时曾发现变更文件名相同但内容错版、两侧都越过实际额度、同引用中途变更来源、依赖原件同长换单可漏检。现已加入拒绝路径。首轮两例测试漏写输出的 action 值，补齐期望后再测。原第 174 槽的终选轮使用独立 request_kind，初版未覆盖。合并复算初版误取后段执行表，槽号检查拒绝后改用[覆盖全部 300 槽的分段评审表](../../../experiments/v0.5/p6_segment/review.md)。原件没有改写。

## 复算方式

从仓库根执行。前两步无需历史文件。示例目录只装合成材料及演示评语，不代表真实独立评审。历史复算需要分段评审已恢复的公开树、原 E2 开放槽和两份校准视图，程序只读指定目录。

~~~bash
set -eu
export PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/scion/tests/test_p6_research_loop.py
BUNDLE=$(mktemp -d)
"$PY" -B -c 'import sys, pathlib; from scion.tests.test_p6_research_loop import bundle; bundle(pathlib.Path(sys.argv[1]), imported=True)' "$BUNDLE"
"$PY" -B -m tools.p6_research_loop "$BUNDLE"
"$PY" -B scion/experiments/v0.5/p6_research_loop/replay.py /home/clawd/research/scion-experiments
R=/home/clawd/research/scion-experiments
D=scion/experiments/v0.5/p6_research_loop
L=$R/v05-p6-loop-calibration-20261226/private
"$PY" -B "$D/calibrate.py" "$R" | cmp - "$L/first.json"
"$PY" -B "$D/calibrate.py" "$R" --details | cmp - "$L/source.json"
~~~

示例全分配为 2，每项各有 1 个合成支持和 1 个未运行。四表的最小可运行结构见测试的 `bundle`，各字段见[设计](../../../design/v0.5/v0.5-p6-research-loop.md#首版输入和可复核范围)。每个 `yes` 均需可回查的原文和真实动作。缺评审行和重复槽拒绝整表。单项缺证在 `checks` 下保留原因，`disputed` 不进入支持数。原表及反例仍须单独封存。只有目录、没有完整原件或缺少可核派发时，不能推断未发生过相关行为。

## 独立评审怎样使用

先冻结原问题和各组可获得的研究机会，列出不含答案的题面、可能区分解释的条件、当前输入、允许的对照、完整源码、外层和主体限额。自主构造的新输入仍可支持探索性发现。若缺预先指定的严格比较条件，独立报告，不回填主比较。两位评审在互不可见的上下文依次完成以下核对。

1. **先读时间线。** 记录最早可反驳判断和原计划。写出该计划在未看到后续证据时本来会怎么走。保留早期故障、印证、放弃和无收益。独立封存初评、所猜处理组及线索。
2. **再看来源。** 逐项说明旧判断在哪个订单和版本成立，当前差异是什么，接收的精确结果支持或排除了什么。核实第一处中断和最早完整见证。检查变更是否确已执行、有无同时改动预算或输入。先看到结论再找相似旧文，或把新行动归给另一会话，不能支持。
3. **最后对账。** 对相同槽的判断、证据、适用范围和动作逐一比较。两人都答是仍需同事件同解释。共同否定记零，分歧和缺证记零且列未知上界。共同支持继承、共同支持改判仍可能来自两个判断，联合项要再检查是否为同一判断和一条行动链。

这些要求只用于评测侧。程序无法认定主张真假、评审是否独立、见证是否最早、实际改动有无研究价值或改判是否原计划内。原逐步工具历史和结构化用户数据都不完整的轨迹、无法机械定位的表达以及超出支持动作范围的情形须留给评审，不能自动得分。下一轮应在干预前测定对照组是否真的有相同的观察机会。若禁用观察就必然无法构成主张，直接比较两组严格链比例只检验工具可用性。研究价值仍需对所有组共用的盲评任务和独立效果证据。

## 联合回归

以仓库根为工作目录，`PYTHONPATH=scion:.`。最终专项共 285 项通过，含 55 项证据闭环、43 项交付、18 项导航、2 项两题接续和 167 项 P7。较大范围回归在启动时收集 1,474 项，全部通过，用时 602.50 秒。此后增加的 8 项闭环反例和 1 项临时隔离探针均包含在最终专项。按当前文件重新收集大范围命令为 1,483 项。下列组合有重叠，不跨命令累加。两题正式入口只使用测试夹具，模型和代理响应由测试提供，不调用外部模型、不启动新的正式批次。

~~~bash
export PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider --tb=short \
  scion/scion/tests/test_{p6_research_loop,p7_prospective_isolation,p7_public_isolation_probe,p7_confirmation_audit,result_delivery,research_set}.py \
  scion/experiments/v0.5/p6_continuity_evidence/test_handoff.py
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider --tb=short \
  scion/scion/tests/test_{contract*,protocol*,decision*,campaign_success_contract,p5_*,p6_*,p7_*,proposal_validation,verification*,cvrp_direct_outer_smoke,warehouse_direct_outer_smoke,public_*,observation_*,analysis_input_limits,code_choice,development_*materials,linked_research_notes,research_*,result_delivery}.py \
  scion/scion/tests/unit/proposal/test_{hypothesis,code}_research_session.py \
  scion/scion/tests/unit/test_v3_problem_boundary_no_cvrp_terms_in_generic_layers.py \
  scion/experiments/v0.5/p6_continuity_evidence/test_handoff.py scion/experiments/v0.5/p6_choice_review
~~~
