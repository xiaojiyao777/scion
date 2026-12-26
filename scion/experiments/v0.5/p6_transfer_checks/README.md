# P6 跨条件离线复核

[事先方案](design.md) · [验收记录和局限](../../../docs/experiments/v0.5/v05-p6-transfer-checks-offline-20261226.md) · [L12–L15 原标准](../../../design/v0.5/v0.5-p6-transfer-decision.md)

本目录负责 L12、L13、L15。仅处理八槽终态既有公开材料和脚本测试。L14 校准另列。未接入研究运行时。原研究、首次复测和本次平衡复测均已结束，勿重新运行矩阵。

## 本机只读复算

从仓库根目录执行。依赖原研究、测前检查、第一次复测及本次四套完整留存。运行框架取旧批 `3eaf9c2e`。原包仅含部分工具，其余辅助模块用本次 `dev` 中从 `4391a1b2` 导出的源码。这样也避免把开发中的 P7 工具与旧运行时混用。若在其他位置重建开发工具，需同版的 `scion/scion`、`scion/tools`、`scion/run_fixed_candidate_funnel.py`、`scion/problems`、`scion/pyproject.toml` 和 `surrogate`，实验脚本保持仓库中的相对路径。

```bash
set -eo pipefail
PY=/home/clawd/miniconda3/envs/claw/bin/python
B=scion/experiments/v0.5/p6_transfer_checks
R=/home/clawd/research/scion-experiments
L="$R/v05-p6-loop-sol62-20261226"
W="$R/v05-p6-transfer-checks-20261226"
P="$L/source/scion:$L/source:$W/dev/scion:$W/dev"
env -i PATH=/usr/bin:/bin PYTHONPATH="$P" "$PY" -B "$B/receipts.py" | cmp - "$W/receipts.json"
env -i PATH=/usr/bin:/bin PYTHONPATH="$P" "$PY" -B "$B/balanced.py" check | cmp - "$W/run.log"
```

[交接核对](receipts.py)按原始请求的作用域和完整可见字节查九次交接。[平衡复核](balanced.py)核定冻结树、两组真实版本、配置、完整顺序和逐项留存，从已有记录重算主比较、旧解映射及资源量。两个命令均不启动求解器。计划在 `balanced/plan.json`，执行状态在 `balanced/positions.json`，每对与交叉检查在 `balanced/summary.json`。例如第一遍 07 等价重编号候选的实际轨迹在 `balanced/1-slot-07-id-candidate/records/observation-000001/subject.result`，反向映回原单的独立检查在同单元的 `map-main/`。

## 离线测试

两题交付测试在 pytest 临时目录各运行一个脚本会话，使用真实公开执行与检查，没有外部模型或正式评价。目录内还包括回读、版本、预算、顺序、失败和映射的反例。可与原订单见证一起复核。开发实现使用同一版 `4391a1b2`，不向已存在的实验输出目录写入。

```bash
env -i PATH=/usr/bin:/bin PYTHONPATH="$W/dev/scion:$W/dev" "$PY" -B -m pytest \
  -q -o addopts= -p no:cacheprovider --tb=short \
  scion/experiments/v0.5/p6_loop_live/test_loop_orders.py "$B"
```
