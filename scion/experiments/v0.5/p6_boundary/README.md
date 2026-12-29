# 同稿后续订单的离线验收

[先行设计与 B01–B09](../../../design/v0.5/v0.5-p6-boundary.md) · [本次记录](../../../docs/experiments/v0.5/v05-p6-boundary-offline-20261229.md) · [交接和旧槽](continuity.md) · [配送](cvrp/design.md) · [仓配](warehouse/design.md)

每题固定主单、完整编辑基线、H 的命题和一份通过开发测试的草稿。两份后续单让预测分别得到支持和被推翻。交换执行次序检查稳定性。这里只用脚本验收工程路径，不接真实模型、生产数据或独立确认。所有读法位于研究会话之外。

## 核对既有结果

在仓库根目录，使用装好项目测试依赖的 Python 环境。下面的读取器不启动求解。旧槽只读盘点与新校准互不供料。路径是本机留存位置，复算需要保留原始目录，因为提交参数中含绝对路径。

```bash
export PYTHONPATH=scion/experiments/v0.5/p7_research_custody:scion/experiments/v0.5:scion:.
export PYTHONDONTWRITEBYTECODE=1
export P6_BOUNDARY_HISTORY=/home/clawd/research/scion-experiments/v05-p6-choice-factorial-sol62-20261229
export P6_BOUNDARY_MATRIX=/home/clawd/research/scion-experiments/v05-p6-boundary-offline-20261229/matrix01
export P6_BOUNDARY_CVRP_X=/home/clawd/research/scion-experiments/v05-p6-boundary-offline-20261229/test-cv1/campaign
python -m p6_boundary.history "$P6_BOUNDARY_HISTORY" | cmp - scion/experiments/v0.5/p6_boundary/history.json
python -m p6_boundary.run audit "$P6_BOUNDARY_MATRIX"
python -m p6_boundary.contrast "$P6_BOUNDARY_MATRIX"
python -m pytest -q -p no:cacheprovider scion/experiments/v0.5/p6_boundary
```

- [run.py](run.py) 的 audit 要求已完成八行、[脚本](script.py)与题侧源文件和派发时的副本一致。[audit.py](audit.py) 从轨迹逐轮重放离线作者的决定，复核会话、投影、[命题交接](continuity.py)、开销、资格、开发检查、源码、观察原件、实收和终态。不会执行留存材料内的程序。逐行结果保存在外置 `result.json`。
- [contrast.py](contrast.py) 在上述实物之外再查首次反馈、每份独立检查首次出现的位置、换稿复测的余量，在内存交换两条路径的检查页，观察脚本下一步是否也交换。只在测试内交换，不写回轨迹。四对内存对照均不是额外研究样本。
- [reading.py](reading.py) 仅使用[合成评审例](test_reading.py)校准读法。两份读法和一次引用复核须指向同样的事前命题及反馈。“自主发现”的分母是全部分配。“反证后改判”的分母只含确认存在冲突和真实行动选择的分配。未知和未运行保留在总表中，给全分配的保守区间。已经确认机会后，评审对后续改判的分歧只影响区间，不删除该机会。这里不为真实模型自动判读文本。
- 未提供外置路径时，依赖真实留存文件的测试会跳过，不能视为完整复算。只复跑新脚本时可把 `P6_BOUNDARY_CVRP_X` 指到新矩阵的 `cvrp-2/campaign`。

## 另建离线复现

```bash
umask 077
offline_parent=$(mktemp -d)
python -m p6_boundary.run run "$offline_parent/matrix"
python -m p6_boundary.contrast "$offline_parent/matrix"
```

该命令启用原生 CLI、真实隔离执行和仓内测试专用微型首筛。模型传输由本地脚本替换，模型名为 `offline-script`。每题四条，顺序固定。目录必须是尚不存在的绝对路径。先写 `plan.json` 和 `offline_source/`，遇到异常停止，保留 `failure.log`、`terminal.json` 和未运行行。进程被强杀而终态未写全时，以计划逐项核对，不能推定已完成。首筛质量未通过但有效执行的情况必须保留，不选优或补位。
