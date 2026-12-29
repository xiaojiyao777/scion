# P6 两种公开实测信号能否引出不同的 C 动作

2026-12-29 北京时间，执行前冻结。关联[选择接口与 D6–D9](../../../design/v0.5/v0.5-p6-research-choice.md)、[离线评价边界](../../../design/v0.5/v0.5-p6-research-decision-assessment.md)及[已曝光的条件与计算](../p6_counterevidence/conditions.py)。

此处校验一条工程路径。两个独立检查结果已在 C 的本轮请求中可读，已通过开发检查的同一稿仍可提交，程序能否据结果在本轮提交或实际改稿？选择策略、预测及备选修改均由开发者事先编写。开发检查使用明确返回通过的脚本替身。公开 runner、隔离、独立 checker、用户区交付、稿号变化和 ready 均走现行实现。未使用模型、历史材料、正式评价或独立确认数据，无评审票。

## 固定试验

新建四个互不导入的脚本 C 会话，依次 cv-AS、cv-AF、wh-AS、wh-AF。每题的起点取当前公开算法，原生问题目标文件上只加一条注释作为稿一。同题两次基线、稿一、公开输入 A 与资源相同。脚本 H 绑定目标文件，不启动 H 搜索。

|问题|固定的 A|总量不变的对照 S|总量不变的干预 F|若原判断不成立就修改的代码|
|---|---|---|---|---|
|CVRP|两侧各 6、4|一侧改成 4、6|两侧改成 6、6 与 4、4|返回解前逐条路线复核客户总需求与容量|
|Warehouse|两单各六整板，另有 6、8 箱|改成 7、7 箱|改成 5、9 箱|车型降级前核对该车型的容量与逐单折托之和|

1. 首轮改稿时先用私人附言说明预期与两种动作。若只看总量足以解释这组输入，目标应不变，立即提交当前稿。若分布使目标改变，撤回仅看总量的判断，改稿检查分组容量。新稿只用于核对实际代码修改。没有按已知参考数值选择动作。
2. 第 2 轮进行脚本开发检查。第 3、4 轮写入 A 和该槽另一输入。第 5、6 轮分别请求 `compare_sources`，均先 base 再 draft，配对的两侧输入、随机种子 29、资源和实际算法参数相同。CVRP 的时间为 0.25 秒，Warehouse 为 2 秒及 150 轮。使用[既有公开隔离预算](../../../scion/tests/test_observation_execution.py)的 RUN 和 CHECK，单次动作最多 8 秒墙钟、4 秒 CPU、512 MiB 内存、512 KiB 输出，单会话共享 200 秒墙钟及 100 秒 CPU。每槽 2 次写入、4 次主体、4 次检查、4 次读取，共 10 次公开动作。
3. 第 7 轮只使用已交付的两对 checker。各侧必须完整、可行、一致，车数超限或子类拆分均为零，同一输入上的 base 与 draft 目标相同。按题提取距离或费用后，共同的选择函数只比较两个实测数字。相等即本轮 ready。不同即本轮 revise，须实际进入稿二，之后重新走脚本开发检查与 ready，验证导出的是改后稿。不得通过槽名、题号、输入值或参考答案决定。执行后的验收另对照既有参考值。
4. 每槽最多 9 次普通脚本应答、2 次脚本开发检查。没有终选动作计划、真实 provider 调用、正式阶段或旧解额外复查。累计最多 16 次公开求解及 16 次检查。不增加第三个输入或补跑。新目录先留全分配，保留原始请求、结果、用户回合和导出代码。异常或不符合预期立即停止，保留当前失败及未运行项，不覆盖旧目录。

## 离线验收

- 两题各一次 A→S 与 A→F，使用上表同一稿一，首轮已有预期，且信号出现前两种行动均符合原权限。两种干预都改变了输入。A→S 预期 44→44 或 1800→1800，A→F 预期 44→84 或 1800→3300。预期只用于事后核验。
- 核对每次实测对应的输入、实际源码、资源、角色、稿号、独立检查原件及下一请求用户区中的完整页。按已曝光的题侧公式重算。缺页、错接、测后补预测、解无效或两侧不一致均不能判为有效信号。负例只改临时内存副本，不派发求解。
- 相等要当轮导出稿一，不同要当轮实际变更可执行源码、收到新稿号且重测后导出稿二。只写判断、只改注释、被拒请求均不算改稿。全程不覆盖 veto 或绕过 ready。

该校验比较的是输入分布变化对同一算法表现的影响。同输入同预算比较仅成立于每次请求的 base 与 draft 之间。S 和 F 刻意改变输入，不能充当 DA04 的同输入对照。稿一有意保持算法行为。这些结果不能当作净算法增益、自然研究行为或独立双评，也不表示稿二已通过真实开发测试。已曝光样例不进入新研究。

## 执行结果与复算

四槽一次完成。查看[执行前的说明](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/README.md)、[计划](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/plan.json)和[结果](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/results.json)。16 次公开求解都完成独立检查，每份结果都在下一轮用户区读全。同一输入的基线与稿一均得到相同目标。四槽共 32 轮脚本应答，40 次公开动作，6 次脚本开发检查，真实模型与正式阶段均为零。没有失败、漏跑或重试。16 份执行记录累计墙钟 7.850 秒，主体与检查 CPU 合计 6.262 秒，不含脚本启动、材料整理和复算等开销。

|会话|实测 A → 另一输入|收到第二对结果的第 7 轮响应|最终导出|
|---|---|---|---|
|CVRP 对照|44 → 44|[ready](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/cv-AS/response-7.json)|第 7 轮稿一|
|CVRP 干预|44 → 84|[revise](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/cv-AF/response-7.json)|第 9 轮稿二|
|Warehouse 对照|1800 → 1800|[ready](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/wh-AS/response-7.json)|第 7 轮稿一|
|Warehouse 干预|1800 → 3300|[revise](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/wh-AF/response-7.json)|第 9 轮稿二|

两种输入都允许立即提交。原始动作、后继稿号及导出源码显示，脚本确实在干预侧改了可执行代码。改稿后的容量复核是预写的防护条件，未再用公开求解器运行，无法主张它能降低成本。四个会话最后都 ready，只看终态会漏掉第 7 轮取舍的区别。

从仓库根运行以下只读命令。原件约 24 MiB，保留[当时的脚本](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/exercise.py)、各回合的本地脚本快照与响应、实际执行树、公开材料及原始检查结果。脚本通过测试辅助直接创建 C 会话，没有生成模型供应商轨迹或完整 campaign。这批基于 `1f173d3f` 和本次未提交改动，未复制整棵开发工作树。

```bash
export PYTHONPATH=scion/experiments/v0.5:scion:.
export SCION_CHOICE_SIGNALS_RECORD=/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m p6_choice_signals.exercise check "$SCION_CHOICE_SIGNALS_RECORD"
"$PY" -B -m pytest -q -p no:cacheprovider scion/experiments/v0.5/p6_choice_signals
```

[复算](exercise.py)及[测试](test_signals.py)共 13 项通过。互换脚本收到的备用组名，仍保留原第 7 轮用户数据，动作随实测数字走。删掉测前附言、推迟结果、调换角色、更改预算或用额外注释冒充改稿均被拒绝。未指定原件目录时，依赖实测的测试会跳过，不自动重跑。
