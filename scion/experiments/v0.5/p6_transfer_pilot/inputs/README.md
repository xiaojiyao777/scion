# 公开订单的离线复核

[事前约定](design.md)给定生成位置，后继展示次序另按[配对设计](../design.md)打乱。[生成器](orders.py)保留原输入、原位置、私有构造分组和失败。先在新文件执行 `write_batch(path, generate(sequence))`，再从该文件 `read_batch(path)`。整表验证后，`public_inputs(batch, sequence)` 才会返回每组的 `problem`、`prior` 一项列表和 `current` 四项列表。列表里只有两题原生订单。作为本次公开材料投放到声明的开发输入目录，`research_input.observations` 仍为空。没有把评测侧生成分组投给 H 或 C。

[输入测试](test_orders.py)只使用 rehearsal 和合成故障，独立核验原解映射、边界与下界，也检查缺件、改写、同源与整个依赖序列失败。配送使用原问题 checker。装载调用隔离的冻结 checker，覆盖 16 个请求，含原单构造解在约束变化后被拒、同车数不同成本、低于下界车型不可行。[曝光反例](test_exposure.py)使用临时目录，不需要旧实验。仓库根目录执行下列命令。

```bash
P=scion/experiments/v0.5/p6_transfer_pilot
PY=/home/clawd/miniconda3/envs/claw/bin/python
PYTHONPATH=scion:. "$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$P/inputs"
```

[公开曝光比对](../exposure_check.py)依赖已保存的具体路径。下面命令只读演练原件，重算不会写回。任何一处缺失、无法解析、展示字节与预期不同或新旧键重合都会抛错。当前批内部的四对等价项单独验证。若对锁定后的 pilot 调用同一审计，还会对照这份已曝光的演练全表。

```bash
P=scion/experiments/v0.5/p6_transfer_pilot
PYTHONPATH="scion:.:$P" /home/clawd/miniconda3/envs/claw/bin/python -B - <<'PY'
import json
from pathlib import Path
from inputs.orders import read_batch
from exposure_check import audit
root = Path("/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/dry01")
print(json.dumps(audit(root, read_batch(root / "private/batch.json")), sort_keys=True))
PY
```

本机 dry01 共 20 个生成位置、16 个内容键。已核 8 棵准备树内 32 处开发、回归与先导支持，25 份配送和 47 份装载正式研究输入。配送 VRP 没有车数上限，同规模、同容量时保守比较实际距离及需求特征，忽略车数。另核终态指向的 267 个公开输入、上次八槽的 8 个预检文件和早期迁移的 8 个题面，共 283 处。上次测前表仅用于核对指定范围和历史缺口。平衡复测按 112 个输入位置逐一核回 7 个预定条件。重复使用仍计位置。

已核范围未发现碰撞。没有打开 P7 私有面板或执行抽样。未复查所有历史、任意脚本动态产生的输入、旧归档和运行期间材料。268 个旧来源缺口继续保留，无法判定全历史独立性。没有从这些检查推断研究者行为、算法收益或确认资格。
