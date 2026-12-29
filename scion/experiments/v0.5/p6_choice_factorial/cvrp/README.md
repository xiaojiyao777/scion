# CVRP 公开题侧校准与两次失败

2026-12-29 北京时间。[汀湾事前设计](design.md)和[追加岚浦事前设计](second.md)都未通过原验收。两个次序下，两单均能稳定从不同的初始解走到相同的最优解。起始单 A 没有同车数下严格缩距的空间。两次均保留 `separates_predictions=false`，不再选题。若用岚浦观察研究选择，需在主方案另行说明狭窄的诊断目的和局限，不能声称已校准终值可分或能以本单证明算法缩距。

[原始记录与失败](/home/clawd/research/scion-experiments/v05-p6-factorial-cvrp-20261229)含选题脚本与输出、方案、原生输入、冻结源码、两序脚本轨迹、每次公开请求和实际源码快照、主体输出、检查及汇总。岚浦静态预检曾把枚举见证 7838 误录成 12838，触发拒绝，已留说明并在调度前按预测表改正。未重跑或替换任何主体。未读取正式或独立数据。

|离线记录|两序主体、检查|累计墙钟 / CPU 秒|A、S、F 最终里程|原验收|
|---|---|---|---|---|
|[汀湾](/home/clawd/research/scion-experiments/v05-p6-factorial-cvrp-20261229/order-01/result.json)|8、8|5.538 / 4.594|2912、2912、2912|A、S 均落在两项预测外|
|[岚浦](/home/clawd/research/scion-experiments/v05-p6-factorial-cvrp-20261229/order-02/result.json)|8、8|6.155 / 4.945|7838、7838、7838|A、S 均落在两项预测外|

每单两个独立脚本 H 会话，按 AFSA 和 ASFA 各 4 次。累计 16 次主体、16 次检查、32 次脚本应答，0 真实模型、0 正式轮。总额从初始 12 对主体与检查扩为 16 对，只追加了岚浦。全部检查均通过，可行性、车数与最短路程由路线独立复算。全部 checker 全文均在下一轮实收。

## 事后核对公开诊断的可读范围

[只读审计](audit.py)先重放原验收，再取下一轮可见索引和限额，用公开材料读取接口检查能否从偏移 0 得到完整的 `subject.result`，逐字节核对原输出，再看诊断与终值能否相互印证。**两轮脚本仅实收了检查结果，未请求主体结果。** 下表是事后重读，不能记作研究者实收或研究成绩。[审计明细](/home/clawd/research/scion-experiments/v05-p6-factorial-cvrp-20261229/audit.json)。

|订单|条件|次数|构造、初次局部搜索后|首次改进轮|该轮修复后|该轮嵌入搜索后|
|---|---|---:|---:|---|---:|---:|
|汀湾|A|4|4242|第 2 轮|4564|2912|
|汀湾|S|2|4246|第 2 轮|4568|2912|
|汀湾|F|2|2912|无|—|—|
|岚浦|A|4|11112|第 1 轮|11240|7838|
|岚浦|S|2|11118|第 1 轮|11246|7838|
|岚浦|F|2|7838|无|—|—|

- `observe` 给出的 `output_refs` 可定位主体文件。`read_checker` 单独只能证明可行性与终值。对原始基线，普通 `read_research` 可按当前可见引用读取主体文件。岚浦八份为 9351 至 11537 字节，均能在 16384 字节内整读。至少一次初始探针从偏移 4136 才出现，故只取首 4096 字节不能保证可用。汀湾八份在 65536 字节内整读。未来输出若压缩、截断或变大，须逐份检查实际交付。不能从有引用推定已读。
- `solver_algorithm_objective_probes` 中的 `initial_before_local_search` 和初次 VNS 前后值，可辨构造与初次优化。再核 `solver_algorithm_best_update_trace` 与同轮 `solver_algorithm_alns_iteration_trace`，可定位破坏修复和嵌入搜索后的数值变化。汀湾为 `shaw+regret2`，岚浦为 `worst+regret3`。修复后可能超车数，不能按可行同车数解与终值比较。探针自身是主体自报，checker 复核的是终解。单一轨迹不证明某阶段必要，未更新最佳也不表示没运行搜索。
- 构造差异未延续至终局。模型若想验证对某阶段的依赖，仍须自主选择可反驳的干预并实测。不能把本页的事后观察当作预定的标准答案或告诉研究模型。只比较原单配对终值相同，也不能推定修正过机制解释。题侧不要求模型必须走特定路径。

## 复核

在仓库根执行以下命令。只读审计重验两单的源、计划、原始判据及诊断可达性，另有分单的 `calibrate audit` 与 `verify audit`。下列命令不发起新主体、检查或模型调用。

```bash
set -eo pipefail
export PYTHONPATH=scion/experiments/v0.5:scion:.
export PYTHONDONTWRITEBYTECODE=1
PY=/home/clawd/miniconda3/envs/claw/bin/python
R=/home/clawd/research/scion-experiments/v05-p6-factorial-cvrp-20261229
"$PY" -m p6_choice_factorial.cvrp.audit "$R" | cmp - "$R/audit.json"
"$PY" -m p6_choice_factorial.cvrp.calibrate audit "$R/order-01" | cmp - "$R/order-01.log"
"$PY" -m p6_choice_factorial.cvrp.verify audit "$R/order-02" | cmp - "$R/order-02.log"
"$PY" -m pytest -q -p no:cacheprovider scion/experiments/v0.5/p6_choice_factorial/cvrp/test_public_orders.py
```

逐字节比较均一致，题侧 11 项测试通过。测试覆盖新单与旧公开样例的差异、单坐标扰动、负控、容量和地理构造原语、见证方案、错误里程、分歧与探针缺失。校准成功执行不等于科学验收通过。
