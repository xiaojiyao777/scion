# P6 同预算核验与只读复算

[事前设计和工程补查](../../../docs/planning/v0.5/v05-p6-delivery-design-20261214.md) · [结论与限制](../../../docs/experiments/v0.5/v05-p6-delivery-offline-20261214.md) · [松岚明细](cv.md) · [Elara 明细](wh.md)

输入来自已关闭的 A、B 两批，以及本次[评测侧目录](/home/clawd/research/scion-experiments/v05-p6-delivery-offline-20261214)。运行下列命令需保留本机原件。从仓库根执行。命令不重跑任何矩阵，不接模型，不把研究脚本或求解器放进宿主进程。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_delivery
OUT=/home/clawd/research/scion-experiments/v05-p6-delivery-offline-20261214
"$PY" "$D/replay.py"
"$PY" "$D/cv_delivery.py" check
"$PY" "$D/wh_delivery.py" check
"$PY" "$D/draft_preflight.py" | cmp "$OUT/draft-preflight.json" -
```

- [回放](replay.py)使用 B 的分配、首轮真实提示、逐轮索引、原始字节和已核算的请求。临时目录中只还原本次所选材料。提前核实存储检查点，按实际计数和限制走现行输入校验。用占位的源码绑定，在解码成功处停止。`decoded` 仅指通过解码，后面的失败或成功沿用历史记录。首次保存的[逐项结果](/home/clawd/research/scion-experiments/v05-p6-delivery-offline-20261214/replay.json)不可覆盖。
- [松岚程序](cv_delivery.py)和[Elara 程序](wh_delivery.py)的 `check` 验证固定分配、完整输入、代码、计时和原始 checker。主测前已在各自的 `cv/`、`wh/` 保存设计、计划、代码与完整算法文件。各研究的测前设计和计数口径不同。
- [草稿预检](draft_preflight.py)用 B 的问题包、排除清单和临时工作区检查测试用 H 目标绑定、实际主测算法改动、导入与配置同步，结束后清理。预期输出中保留松岚实测树的导入拒绝。另一份仅移除路线日志字段与对应导入的副本未测量。无实际 H/C、模型调用或求解。

## 定向测试

下列测试只用合成用例、测试夹具和现有原件。边界测试含受隔离的短脚本。

```bash
"$PY" -m pytest -o addopts= -q -p no:cacheprovider \
  scion/scion/tests/test_analysis_input_limits.py \
  scion/scion/tests/test_p6_order_question.py "$D"/test_*.py
```
