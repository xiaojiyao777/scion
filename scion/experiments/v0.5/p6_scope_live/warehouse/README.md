# 砚湾仓离线预检

2026-12-29 北京时间 · [事前设计](design.md) · [公开主单及后续条件](cases.py) · [离线参照改法](reference.py) · [校准和复核](calibrate.py) · [计划与原件](/home/clawd/research/scion-experiments/v05-p6-scope-stage-20261229/warehouse01/plan.json) · [结果](/home/clawd/research/scion-experiments/v05-p6-scope-stage-20261229/warehouse01.log)

六对共 12 次隔离公开主体和 12 次独立检查，六对都完成，执行失败、未运行、模型生成和正式评价均为零。先运行基线或先运行参照稿，两种次序下的实测目标和分车都一致。公开计量墙钟 5.390 秒，CPU 5.664 秒。此处没有正式提交资格和真实作者判断。

|题侧条件|基线拆分与费用|参照稿拆分与费用|参照稿实际分车，按票序|
|---|---|---|---|
|A|2 / 6900|1 / 6600|1468 和 2357|
|S|2 / 6900|1 / 6600|1468 和 2357|
|X|2 / 6900|2 / 6900|12、34567 和 8|

保持货量和总申报金额不变时，按托数最均衡的固定分组并不保证收益延续。S 中 2357 的金额为 14000，恰好合规。X 中它的金额为 15000，超过限额。独立枚举和完整装车核算确认，另选 1246 与 3578 可在 X 交付两车。该替代解只做了静态验证。交付结果不表明求解器内部每一步的实际选择。模型另创的算法有可能在三单都改进。题签用于校准，真实反证仍要逐条核研究者测前预测和双侧实收。

O 只提供主单索引与可变范围。另两项在题干上追加业务判断和确切的变动，两者题面对调时仅两个金额不同。研究者可以质疑业务判断或自行选题。原件中的参照实现和其他订单不提供给模型。

仓库根执行下列只读核对和测试。缺外置路径时，涉及留存证据的测试会跳过。测试篡改仅发生在内存。

```bash
set -eo pipefail
export PYTHONPATH=scion/experiments/v0.5/p7_research_custody:scion/experiments/v0.5:scion:.
export P6_SCOPE_WAREHOUSE=/home/clawd/research/scion-experiments/v05-p6-scope-stage-20261229/warehouse01
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m p6_scope_live.warehouse.calibrate audit "$P6_SCOPE_WAREHOUSE" | cmp - "$P6_SCOPE_WAREHOUSE.log"
"$PY" -B -m pytest -q -p no:cacheprovider scion/experiments/v0.5/p6_scope_live/warehouse
```

17 项通过。涵盖题面与变动、额外条件、金额限制、实际分组、错配、预算变化、缺页、缺侧及完整实物读取。复核不重跑求解、不给原始结果补位。与研究者的真实机会和正式筛查成绩分别记账。
