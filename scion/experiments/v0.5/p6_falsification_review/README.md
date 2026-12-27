# P6 自主反证研究的事后复核

[冻结设计](../p6_falsification_live/design.md) · [逐槽去向](terminal.md) · [逐卷见证](witnesses.md) · [分析和结论](../../../docs/experiments/v0.5/v05-p6-falsification-postrun-20261227.md)

这是对 2026-12-27 这一批的只读检查。保留预注册提交 efee22c3，运行基线 b3823fad。执行记录与评审材料留在 Git 外。以下命令从仓库根、原环境运行，不启动研究、不发生成请求、不执行证据代码。仅复算既有票，不重新制包、封卷、选材派发或发探针。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
E=scion/experiments/v0.5
X=$E/p6_falsification_live
R=/home/clawd/research/scion-experiments
B=$R/v05-p6-falsification-sol62-20261227
W=$R/v05-p6-falsification-review-20261227
export PYTHONPATH="$X:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
"$PY" -B "$X/audit.py" --study
"$PY" -B "$E/p6_falsification_review/facts.py"
"$PY" -B "$E/p6_falsification_review/cvrp_check.py"
"$PY" -B "$X/judging.py" report "$B" "$W"
```

- [原生账和留存](../p6_falsification_live/audit.py)核对准备快照、原始分配、实停、全表、资格及每个已启动位置。对照[保存的复核](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/terminal-audit.json)及[发表分母](/home/clawd/research/scion-experiments/v05-p6-falsification-sol62-20261227/operator/selection.json)。空位的 missing 与已启动位置丢失原件分开。
- [补充事实](facts.py)按本批原始记录核交接、限额、输入、公开实跑版本、送筛投影、失败和正式比较。沿用[上一批的只读函数](../p6_inquiry_review/delivery.py)，对未达 checker 的公开失败单独留位。手填种子和求解时限相同仍可能资源上限不同。selected 和 read 的三项顺序是观察、请求、检查。H 与 C 的跨人核对仅作描述。正式的案例及逐种子结果来自对应 metrics 原件，未重跑求解器。对照[补充输出](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/facts-final.json)。
- [冻结双评程序](../p6_falsification_live/judging.py)核对[封存材料](/home/clawd/research/scion-experiments/v05-p6-falsification-review-20261227/records)、两轮原票、匿名编号、逐字引文和同链物证。判定按[原 20 项](../p6_inquiry_live/rubric.md)及[本批增补](../p6_falsification_live/rubric.md)。正式结果仅在评审之外解释。复算所需的源码、原件与环境均保留在本机。
- [配送算术复核](cvrp_check.py)仅解析作者自己写的订单数据。总需求恰为四车容量，最轻五位也超出单车容量，因此每辆车恰四位。枚举满载四元组，每组 24 个顺序按逐边欧氏距离四舍五入，递归覆盖剩余客户，取所有完整分组的最短里程。见[结果](/home/clawd/research/scion-experiments/v05-p6-falsification-check-20261227/cvrp-arithmetic.log)。这是评测侧事后计算，不回填作者实收、方向承诺或改判。
