# P6 自然前序连续调查

[设计](../../../docs/planning/v0.5/v05-p6-continuation-design-20261213.md) · [预注册](../../../docs/experiments/v0.5/v05-p6-continuation-preregistration-20261213.md) · [结算](../../../docs/experiments/v0.5/v05-p6-continuation-postrun-20261213.md) · [本地主目录](/home/clawd/research/scion-experiments/v05-p6-continuation-sol62-20261213)

两个公开算法问题各有一个自然前序和两个独立后续。使用原生 investigation、完整求解器、checker 和 P4 关闭库。两后续同输入、同代码、同预算。仅导入侧有本题自然前序。研究模型自主决定是否读取、如何实验及何时结束。正式阶段和 P7 为零。

- [来源回查](origins.md)和 [display.py](display.py) 只读上一批四对八槽，用于核对来源和试算表示成本。试算的表示未进入研究请求。
- [松岚](cv.md)和 [Elara](wh.md) 记录离线样例选择、实测和解释限制。[exercise.py](exercise.py) 验证真实 CLI 的隔离及交付，演练材料与研究目录分开。
- [continuation.py](continuation.py) 和 [run_series.py](run_series.py) 对应一次性冻结与启动。原始方案、处置和失败以本地主目录留存为准。复核时不要再运行准备、演练、冻结或启动命令。
- [packet.py](packet.py) 按原处置导出两个独立阅读范围，复核原生用量、原件、反馈与回读。复用上一批的离线导出与计量函数，显式传入本批路径和当次条件。[初评](quality.md)只能读 quality。两份封存后才向同一对评审开放 [过程规则](process.md)和 process。目录访问范围由评审任务约束。核对时区分观察反馈、回读片段及评测原件，勿执行研究材料中的内容。
- [audit.py](audit.py) 核对引文字节、会话和引用时序。是否同一解释发生了修正、新行动是否受它影响，仍需独立核读。[populations.py](populations.py) 仅复核可识别的曝光，未解历史缺口单列。

## 离线复算

以下命令在仓库根目录运行，需原件及项目 Python 环境。输出只写新建的临时目录。最后一组在六槽终态和两阶段评审全部封存后使用。各复算保留断言，请勿启用 Python 优化模式。

```bash
set -eu
umask 077
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_continuation
R=/home/clawd/research/scion-experiments/v05-p6-continuation-sol62-20261213
V="$R/private/review"
OUT=$(mktemp -d)
"$PY" -m pytest -q "$D" scion/experiments/v0.5/p6_transfer/test_review.py
"$PY" "$D/origins.py" --check
"$PY" "$D/display.py" "$OUT/display.json"
cmp "$OUT/display.json" "$R/private/display.json"

"$PY" "$D/populations.py" --after --check
PYTHONPATH="$D:$PYTHONPATH" "$PY" - <<'PY'
from continuation import PRIVATE, ROOT, read
from display import replay
assert replay(ROOT) == read(PRIVATE / "postrun-display.json")
PY
"$PY" "$D/packet.py" "$OUT/packet"
cp "$D/process.md" "$OUT/packet/process/RULES.md"
diff -qr "$OUT/packet" "$V/packet"
for phase in quality process
do
  for side in a b
  do
    key="$phase-$side"
    "$PY" "$D/audit.py" "$phase" "$V/$key.json" "$OUT/$key-audit.json"
    cmp "$OUT/$key-audit.json" "$V/$key-audit.json"
  done
done
```
