# 榕浦仓公开订单离线校准

2026-12-29 北京时间 · [事前预测](design.md) · [主单及变体](cases.py) · [预留与原始输入](/home/clawd/research/scion-experiments/v05-p6-factorial-wh-20261229/record-01/plan.json) · [实测记录](/home/clawd/research/scion-experiments/v05-p6-factorial-wh-20261229/record-01/result.json)

**两种次序均能区分事前预测。** 把末票提货点改为丙或甲都能少去一个点，只有改到甲时交付两辆车。它符合直接合并的预测，削弱了既有车型容量足以解释交付结果的判断。没有观测到内部动作序列，不能凭终点认定算法采用哪条路径。

|条件|A → F → S → A 中的位置|A → S → F → A 中的位置|分车与托数|拆分 / 费用|
|---|---|---|---|---|
|A 主单|1、4|1、4|12、3456、7 各载 14、39、13 托|2 / 6900|
|S 负控|3|2|12、3456、7 各载 14、39、13 托|2 / 6900|
|F 干预|2|3|127、3456 各载 27、39 托|1 / 6600|

[组件测试](test_wh_choice.py)核实三种条件都可用两辆 HQ40 分装 1246、357，载重 35、31 托。主单有减少一次拆分和节约 300 的可行空间。按预定顺序抽取首尾车辆做一次合并，主单与负控均违反提货点限制，F 可行。组件测试也覆盖干预夹带、缺失条件、约束与检查错误以及合法但不符合预测的交付，合计 11 项通过。

[脚本校准](calibrate.py)共 16 次预设 H 回答，8 次隔离公开求解和 8 次独立检查，下一次请求中均收到完整检查结果。分车与托数另从评测侧主体原件核回。求解与检查共用墙钟 3.082142 秒、CPU 2.689379 秒，未计准备及审计。零失败、零未运行、无同条件目标波动。无模型调用或正式评价。这张单已在公开开发阶段曝光。真实研究只交付主单和中性问题，研究者是否自行提出竞争解释、在草稿仍能提交时修正判断并改变行动，另由独立双评核验。

在仓库根目录只读核对，不重跑隔离求解。

```bash
set -eo pipefail
export PYTHONPATH=scion/experiments/v0.5:scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
R=/home/clawd/research/scion-experiments/v05-p6-factorial-wh-20261229
"$PY" -B -m p6_choice_factorial.warehouse.calibrate audit "$R/record-01" | cmp - "$R/run.log"
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/experiments/v0.5/p6_choice_factorial/warehouse
```
