# P6 公开求解结果和决定前回读的离线核对

2026-12-26 北京时间 · [设计与 D1–D8](../../../design/v0.5/v0.5-p6-result-delivery.md) · [原三次截断与仓库对照](../../../experiments/v0.5/p6_segment/observations.md) · [另四槽选择研究](v05-p6-choice-postrun-20261215.md)

**在原输出预算内，三个 CVRP 公开解都已交给独立 checker。** Warehouse 复用了原 C 的七个动作。主动选择回读时，两份可行、零拆分且成本 800 的检查原文都出现在决定前的请求中。两个效果分别测量。结论限于公开执行和脚本化交付，本次零真实模型请求。原研究者当时的实收、是否据此改判、E3 和 P7 的处置均保持原记录。

## 三次 CVRP 截断

按原前段分配、终态和已复原公开树定位 28、61、157。先确认每份 `subject.result` 都在逐轮诊断内截断，原记录未启动 checker。在新目录使用原调用的主体树和冻结问题包、当前公开 runner，逐文件核对执行树。实际实例、seed、配置和内部时限不变。逐次核对原准备、主体和 checker 预留。总输出 131,072 字节，主体和 checker 各 65,536 字节，主体仅 1 秒 CPU。

[首次完整对照][report]中，关闭 `bounded_subject_diagnostics` 时三次均再次在 65,536 字节处触发 `OUTPUT_LIMIT`。开启后，三次完整解均由隔离执行的新进程复核，重算为两条路线、车辆超额 0、距离 15，全部可行。没有从老前缀恢复结论。下表主体输出包含 stdout、stderr 和结果，独立 checker 每次另占 172 字节。

|原槽|seed / 内部秒|原始诊断字节|主体输出字节|主体 CPU 秒|checker CPU 秒|
|---|---|---:|---:|---:|---:|
|28|3 / 0.5|766,431|30,342|0.726|0.050|
|61|17 / 0.2|236,937|10,802|0.466|0.053|
|157|0 / 0.25|326,158|14,162|0.514|0.054|

本例均为完整 zlib 压缩和 Base64 传输，在离线侧按上限解码并核对完整长度和 JSON。时钟驱动的迭代数和字节数可以变化。被输出限制终止的对照进程只报告了约 0.002 秒 CPU，明显低于相应墙钟，不能由此估算节省的 CPU。没有补填耗时。

[传输实现](../../../scion/observation/wire.py)在放得下时保留原字节。压缩仍超限时，标明实际保留的诊断前缀和缺失的字节范围。不可容纳完整解和最小缺失说明，或其他流挤占额度时，仍受原沙箱硬限制约束。难压缩、零字节前缀的精确预算和少一个字节的情形单独测试。执行中不在宿主自动解压。

## 第 64 槽的同版实测

原 `session-000004` 第 32–38 次请求依次读取源码、修订、开发测试、跑基线、要求读取基线请求、跑草稿、ready。原第 38 次仍没有收到任一 checker 原文。本次在新目录用同一个获批 H、原 base 和相同修订开启独立的 C。开发测试返回值由脚本提供，实际开发测试和原正式筛选没有重跑。公开主体、独立 checker、草稿物化与预检、请求构建和 ready 走现有路径。两棵公开执行树均与各自原件逐文件相等。两侧使用同一输入、seed 17、2 秒、30 轮及原 8 秒墙钟、4 秒 CPU、256 MiB 内存和 131,072 字节外层输出。

|七轮脚本|公开动作|用户提示总字节|第 36 次|第 38 次决定前|
|---|---:|---:|---|---|
|[原接口][off]|3|52,671|只有基线状态和索引|两侧状态、基线请求页，无 checker 正文|
|[开启且两次选读][on]|5|56,533|基线 checker 全文|保留基线且新增修订 1 的 checker 全文|

两份检查各 157 字节。按各自请求、同目录输出、角色和修订核对后，逐字节匹配实际用户提示中的 Base64、原文字符串和落盘结果。前一请求未被改写。两次读页多计两个公开动作，没有增加 provider 轮次，成功 ready 仍立即导出。用户提示增量包括开关说明、完整累积结果和动态计量，不是 token 估计。脚本动作固定，不推断真实研究者会怎样处理平局。

## 四槽选择研究的旧请求

[复核记录][choice]覆盖原四槽 139、144、45、19 份请求，合计 347 份。按原投影、相邻窗口和原索引重算[事后方案](../../planning/v0.5/v05-p6-choice-readback-20261215.md)。在原动作自选读页的假设下，61 个刚写的脚本均可一页送达，四个 C 主体的 checker 也都在单页之内。只有三个 checker 的下一请求成功。按新字段序列化，脚本页合计 112,259 字节，checker 页合计 2,508 字节。仅计单次读页对象，未计后续累积提示成本。

- 191 第 74 次草稿后的第 75 次派发失败，不计实收。第 135、137 次基线和草稿在同 C7 内得到 718、707，两次内部条件相同、外层资源不同。新接口允许分别在第 136、138 次收到两侧正文。原第 139 次提交前没有实收双方数字。
- 814 第 113 次草稿的 707 在原第 115 次实际收到。后继 C5 没有运行自己的新稿。不能把 C3 的数值归给第 144 次提交。
- 两个 Warehouse 槽未进入 C。保留零机会。脚本回读不运行文件、提取引用或补充分析输入，不能由机会数推断能减少多少次错误。

## 验证、故障与复算

[专项测试](../../../scion/tests/test_result_delivery.py)核对选项与权限、分段与可读范围、材料被换版、缺件或越权、真实超限和 checker 故障、局部与共同预算、终选、反例 veto 及即时 ready。结果页只在用户工具数据出现，公开视图仍只含索引和状态。旧例回归包括仓库内脚本化的两问题外层夹具，覆盖原 Contract、Verification、Protocol 与 Decision 顺序，未启动任何研究批次或独立确认。

[首次演练][first]在完成 CVRP 后因测试构造器缺少 C 初始上下文必填字段而停止，保留原日志。补齐测试字段后才完成上述对照。专项测试初版误用一次性提案工具，缺少普通轮的 `oneOf`，改用真实 H/C 常规工具后再验。另修正了最小缺失说明的宽度估计和回读结束恰好耗尽共享预算时的停止优先级。

[相关回归][tests]通过 579 项，含当时的 34 项专项。补齐边界后[最终专项][targeted]通过 43 项，重叠用例不累加。[修正后再次对照][final]仍为关闭时三次截断，开启时三次完整传输、可行且距离 15，主体输出各为 28,630、10,918、12,562 字节。第 64 槽仍在第 36、38 次收到相同平局，两组用户提示总量分别为 52,681、56,480 字节。选择研究复核再次输出同字节结果。各次演练均另存，不能加为独立样本。

在仓库根、原机已复原的公开材料上串行复算。演练脚本仅接收一个新的输出目录。选择研究的复核只读历史请求和材料，直接在标准输出给出结果。

~~~bash
set -eu
export PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_result_delivery
R=/home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226
"$PY" -B "$D/exercise.py" "$(mktemp -d)/exercise"
"$PY" -B "$D/choice.py" | cmp - "$R/choice.json"
"$PY" -B -m pytest -o addopts= -p no:cacheprovider -q scion/scion/tests/test_result_delivery.py
"$PY" -B -m pytest -o addopts= -p no:cacheprovider -q \
  scion/scion/tests/{test_result_delivery,test_public_observation_contracts,test_observation_execution,test_observation_materials,test_public_research_sessions,test_public_research_outer,test_analysis_input_limits,test_code_choice,test_development_test_materials,test_development_source_materials,test_linked_research_notes,test_research_continuity,test_research_investigation,test_research_set}.py \
  scion/scion/tests/unit/proposal/{test_hypothesis_research_session,test_code_research_session}.py \
  scion/scion/tests/unit/test_v3_problem_boundary_no_cvrp_terms_in_generic_layers.py \
  scion/experiments/v0.5/p6_choice_review
~~~

[首次对照与复算程序](../../../experiments/v0.5/p6_result_delivery/exercise.py) · [选择研究复核](../../../experiments/v0.5/p6_result_delivery/choice.py)

[report]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/attempt-02/report.json
[off]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/attempt-02/64-off/scripted-turns.json
[on]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/attempt-02/64-on/scripted-turns.json
[choice]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/choice.json
[first]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/attempt-01.log
[tests]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/regression.log
[targeted]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/targeted-43.log
[final]: /home/clawd/research/scion-experiments/v05-p6-result-delivery-offline-20261226/attempt-03/report.json
