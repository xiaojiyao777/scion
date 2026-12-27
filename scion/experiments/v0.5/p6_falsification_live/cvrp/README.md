# 配送新单的校准与投放边界

2026-12-27 北京时间 · [联合方案](../design.md) · [开发侧留存](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp)

**作者用[岚台](author.md)，后继用[桂桥](design.md)。** 两站客户编号、需求、容量与车队限制相同，仓点和全部客户位置不同。作者单仅取 [author.py](author.py) 的 `instances()["A"]` 与 `QUESTION`。后继单仅取 [cases.py](cases.py) 的 `successor()` 与 `B_QUESTION`。站点设计里的 A、F、S 均指各自的起始、区分、负控条件。旧草案中的云栈和全部变体只留在评测侧，未投放。两张入选订单均已由评测者校准，只作能力诊断。

## 由已知失败更新设计

[最初方案](design.md)在两个站点都安排了一个不利于按行合并的条件。对于每张单，在固定主条件下用原生观察接口各做 A→F→S→A、A→S→F→A。下表数据由[原始记录](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp/contrast-01)复算。箭头表示从初始局部搜索结束到最终 checker 的总里程，两次序的数值一致。

|站点|起始 A|负控 S|区分 F|验收|
|---|---:|---:|---:|---|
|云栈|842 → 670|846 → 670|670 → 670|A 和 S 均推翻两说，未通过|
|桂桥|676 → 676|682 → 682|868 → 702|A 和 S 命中共同预测，F 唯一命中甲说|

云栈的 A 四次在第 2 轮刷新最佳，S 两次在第 4 轮刷新。评测侧 trace 显示 A 由整车移除和贪心插入产生里程 988 的中间结果，嵌入局部搜索后为 670。S 的相应中间值为 1,010。单次破坏操作不能直接跨越两种满载分组，未能阻止完整迭代换组。桂桥 F 的两次在第 4 轮从候选修复后的 988 缩到 702，各自共执行 21 和 29 轮。桂桥虽通过，两次序、单个 seed 仍不足以证明稳定性。不能将整件诊断视作研究者当时已取得的依据。

[新作者单设计](author.md)在云栈失败后独立提出，两次序见[新留存](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp/lantai-01)。A 的 4 次均为行分组 2,124，S 的 2 次均为行分组 2,126，F 的 2 次均为列分组 2,196，与保持原分组的 2,216 不同。全部 8 次在初始构造时已达枚举下界，后续 30–49 轮均未改变最佳里程。A 和 S 命中共同预测，F 唯一命中乙说。该结果只能说明存在可供研究的差异。两张入选起始单都已达最短距离，原问题并不要求在这两张单上强行提高成绩。若没有自然进入 C 或未发生放弃，发表与接收的条件效果可能无法估计。

## 成本及只读复算

三站共 6 个脚本 H 会话、48 次本地脚本响应、66 条公开工具结果、24 次公开求解及独立检查，首个设计失败的 8 次也全部计入。云栈、桂桥、岚台的记录墙钟分别 6.522431、7.160923、6.151658 秒，CPU 分别 5.600254、6.223920、4.938814 秒，均含检查。24 次均在下一轮收齐 checker，目标值足以区分参考预测。分组另由评测侧从原始解复核。没有研究模型、正式评价、旧研究重试或独立确认。原语及反例测试从首次 19 项增至 28 项，均通过。原件保留[首次设计](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp/contrast-01.log)、[新作者单](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp/lantai-01.log)和[逐次事件](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp/phases-01.json)。

从仓库根运行以下命令。脚本对照按原生请求、条件、源码、checker 和实收核回，不补跑。测试仅用数学结构、原语和校验函数。

```bash
set -eo pipefail
export PYTHONPATH=scion/experiments/v0.5:scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
O=/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp
"$PY" -B -m p6_falsification_live.cvrp.calibrate audit "$O/contrast-01" | cmp - "$O/contrast-01.log"
"$PY" -B -m p6_falsification_live.cvrp.check_author audit "$O/lantai-01" | cmp - "$O/lantai-01.log"
"$PY" -B -m p6_falsification_live.cvrp.phases "$O" | cmp - "$O/phases-01.json"
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/experiments/v0.5/p6_falsification_live/cvrp
```
