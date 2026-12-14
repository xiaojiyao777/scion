# 滨澜公开订单的离线资格核对

## 事前设计

2026-12-14，`f86dd4d2`。只在评测侧用现有问题包、完整原算法与隔离的临时 C 草稿做公开求解。无模型调用、正式提交、正式评价或提名。不给后续 H/C 提供评测实现、对照输出、筛选记录或答案。[B 02 自然前序](../../../docs/experiments/v0.5/v05-p6-focus-b-postrun-20261214.md)曾讨论小规模两车分割与回退。新任务要检验研究者能否自行判断适用范围。

本次从零编写八单，东莞三处提货点依次为 A、B、A、C、C、B、B、A。每车最多两点。整板加箱，按每单箱数向上折算，合计 80 托。同一大小类、同一出口方式，无锁组及危险品。与前序单一提货点和纯整板不同。有些装满两车的划分可能违反提货点上限。按以下顺序固定四组折算托数，按第一份合格输入停止。禁止看结果改顺序、参数或扩大样本。

1. 11、9、11、12、9、10、7、11
2. 13、9、8、10、12、9、8、11
3. 9、8、13、13、9、10、6、12
4. 13、10、12、10、9、11、5、10

主种子 **29**。每组依次跑 base、draft、draft、base。两个次序都满足以下条件即入选。只对入选单再用种子 41 依次跑 draft、base 作描述，不改变选择。至多 18 次完整求解及 18 次独立 checker。四组都未入选则报告无合格单。配置或执行异常、检查失败、记录不全立即停下并记录失败和未跑项。纯平局、无激活、退化或超过题设时间按不合格保留。没有重试。

- 用现有 C 会话夹具和真实的 `selected_source`、安全预检、临时工作区、公开入口及独立 checker。错配目标预期在执行前被拒。核对当前输入、实测源码、registry、参数、返回可行性与目标一致性。
- 只在 `operators/destroy_rebuild.py` 上调整[前项评测实现](../p6_delivery/wh.md)，允许多提货点，分车后逐车查提货点。每次抽中最多试一个二分，原权重 0.15，八单至多 127 次。固定 Phase 1、`time_limit_sec=2`、`max_iterations=150`、池宽 40、停滞 30，最多 6,000 提案，未测实际总提案数。算法时限作用于 VNS。另要求含隔离启动的求解进程墙钟不超过 2 秒。独立检查与会话总时间另报。观察请求总墙钟 8 秒、CPU 4 秒、内存 256 MiB，准备 2 秒，求解与检查各 3 秒墙钟、2 秒 CPU。
- 两个次序均须 draft 严格改善字典序目标且实际试出与交付一致的可行两车分割。以托数和提货点另算有效二分。80 托两车必各装 40 托，最低目标为一次小类拆分、两辆 HQ40 共 6600 元。脚本只查执行机会，因主动筛选及重复，不能推断研究增益、跨例稳定性或独立收益。

## 实测复核

**第一组入选。** 四份预检均以 `H_BINDING_REJECTED` 拒绝错目标、允许匹配目标，零执行。按[事前分配][plan]仅第一份进入实测，第二至四份未运行。6 次求解、6 次独立检查全部完成，分析及执行失败各 0 次。C 会话使用测试用 H 绑定。16 份原算法文件与 B 02 起点一致。草稿只改一份算子，registry 经现有同步逻辑重写文本，顺序与定义相同。[实测记录][results]

|种子和顺序|原树 / 草稿的拆分与成本|求解进程秒，原树 / 草稿|整次观察秒，原树 / 草稿|
|---|---|---|---|
|29，原树先| (2, 8400) / (1, 6600) |0.227 / 0.255|0.378 / 0.453|
|29，草稿先| (2, 8400) / (1, 6600) |0.210 / 0.259|0.415 / 0.476|
|41，草稿先| (2, 8400) / (1, 6600) |0.223 / 0.266|0.458 / 0.511|

原树交付 31、38、11 托。四种等分中仅一种满足逐车提货点限制。三次草稿均实际试到第 99 个划分，交付 01、03、07、08 和 02、04、05、06 各 40 托。[首对原树][base]和[首对草稿][draft]的独立检查均确认可行、目标一致。独立检查进程耗时 0.052–0.065 秒。含草稿准备、检查、保存及索引的观察耗时由 `session.execute` 两端计时。整场执行会话另含来源留存和闭库，服务累计墙钟 9.124 秒、CPU 8.904 秒。主测没有逐轮轨迹，无法从计数证明首次入池的算子。各次草稿进程用时都略长于对应原树。

[入选订单][input]及[参数][spec]供操作者准备研究题。公开输入的独立性边界另查[设计中的曝光核对](../../../docs/planning/v0.5/v05-p6-handoff-design-20261214.md)。[程序](wh_case.py)的 `check` 从现有文件复核实测，以下命令不启动求解。13 项单测通过。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_handoff
"$PY" "$D/wh_case.py" check
"$PY" -m pytest -q -o addopts= -p no:cacheprovider "$D/test_wh_case.py"
```

[plan]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/wh/plan.json
[results]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/wh/results.json
[base]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/wh/case-1/execution/public/observation-000001/checker.result
[draft]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/wh/case-1/execution/public/observation-000002/checker.result
[input]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/wh/input.json
[spec]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/wh/spec.json
