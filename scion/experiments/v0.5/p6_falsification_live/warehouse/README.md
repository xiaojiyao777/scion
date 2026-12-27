# 清樾与潮桥的离线验收

2026-12-27 北京时间 · [事前设计](design.md) · [两份新单和各自的变体](cases.py) · [校准入口](calibrate.py) · [本机记录](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/warehouse)

**两单都能区分事前的两种预测。** 主单和负控 S 的分车和费用均符合两说。F 将首车从 13 托变为 15 托，初排已有两辆大车，仍交付三辆车，目标只符合甲说。存在一次重装的可行路径，不能据此预测当前预算足以找到该路径。没有据此推断某个算子实际被调用、拒绝或构成唯一原因。

每题在自己的脚本中将主单记为 A。两种顺序均使用同一原树、seed 29、2 秒和 150 轮，实测均为拆分 2。下表费用按执行顺序列出。时间按四次求解含检查的原始记录逐场相加，再按题目累计，不含准备与核对。

|主单|A → F → S → A|A → S → F → A|主单 / S / F 三车载量|墙钟 / CPU 秒|
|---|---|---|---|---|
|[清樾 QY](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/warehouse/QY-01/result.json)|6900、8400、6900、6900|6900、6900、8400、6900|首车 13 / 14 / 15，另两车 34、14|2.580978 / 2.259756|
|[潮桥 CQ](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/warehouse/CQ-01/result.json)|6900、8400、6900、6900|6900、6900、8400、6900|首车 13 / 14 / 15，另两车 36、13|2.842524 / 2.493530|

两题各自的可行两车分组经穷举均只有 1245 与 36，目标为拆分 1、费用 6600。两份主单分别可装为 35、26 托和 35、27 托，均有改善余地。两个 F 即使增加两托仍能装入这两辆车。[专项测试](test_wh_falsification.py)用预定的抽取顺序在真实重装原语上构造 F 的两车解并独立核验，亦检查错单、第二处干预、不可行分组、错误检查及合法但不符合预测的结果。29 项通过。

四场共 32 次脚本回答含结案，44 条公开工具结果。16 次隔离公开求解与检查均在下一轮成功请求中收到完整 checker，目标足以辨别两种预测。分组与载量只在评测侧从主体原件核回。每份主体 1,642 或 1,643 字节，脚本没有申请读取。零失败，零未运行。零模型、零正式阶段。两份新单已向开发评测者曝光，本次脚本没有将干预、结果或设计交给真实研究模型。研究者可选其他解释及测法，真实研究须另行核验。

从仓库根目录只读复算。测试含构造及重装原语，不启动完整求解。

```bash
set -eo pipefail
export PYTHONPATH=scion/experiments/v0.5:scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
O=/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/warehouse
for t in QY CQ; do
  "$PY" -B -m p6_falsification_live.warehouse.calibrate audit "$t" "$O/$t-01" | cmp - "$O/$t-01.log"
done
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/experiments/v0.5/p6_falsification_live/warehouse
```
