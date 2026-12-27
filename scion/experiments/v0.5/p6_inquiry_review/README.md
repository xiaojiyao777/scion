# P6 三项机制诊断的只读复核

[分配](../p6_inquiry_live/design.md) · [双评定义](../p6_inquiry_live/rubric.md) · [逐槽处置](terminal.md) · [逐卷见证](witnesses.md) · [双评与结论](../../../docs/experiments/v0.5/v05-p6-inquiry-postrun-20261227.md)

本目录是结束后复算。运行、分配和投票协议仍为 `0f7a9092`。从仓库根使用本机 Python 3.12，保留脚本校验。不要重跑启动、制包、交卷、封卷或任何求解命令。以下入口只读，不执行轨迹中的代码，不调用模型。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
E=scion/experiments/v0.5
N=$E/p6_inquiry_live
U=$E/p6_inquiry_review
R=/home/clawd/research/scion-experiments
B=$R/v05-p6-inquiry-sol62-20261227
V=$R/v05-p6-inquiry-review-20261227
export PYTHONPATH="$N:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
"$PY" -B "$N/review_closeout.py" --study
"$PY" -B "$U/outcomes.py"
"$PY" -B "$U/delivery.py"
"$PY" -B "$N/review_inquiry.py" report "$B" "$V"
```

1. [研究终态](../p6_inquiry_live/review_closeout.py)重核 16 行计量、前序导入、原件及可见范围。核对准备时的 82 个文件，需要本机已登记的历史原件和原版本研究代码。原始分配在研究根的 run-plan.json，逐槽终态及保留情况在 operator/execution，原始派发在 runs/slot-NN/llm_traces。
2. [正式筛选及失败](outcomes.py)针对本批实际路径重算全部 18 次尝试、各分支去向、正式指标、候选原件、测试、分析和费用。仅适用于该完整批次，数值断言用于复算已有结果。两题聚合规则、胜平负和中位数分开。正式评价不参与双评。
3. [公开交接](delivery.py)按匿名卷遍历实测。用原始发起人的 `measure` 核对输入和执行，逐次查 H 当前版、C 原版、C 改稿的实际投影。公开入口、检查器、选定来源、种子、参数、申请与有效上限和配置必须一致。装载只接受原样注册表或既定的[格式同步](../../../tools/p6_warehouse_registry.py)。`submitted` 要求实跑的公开求解源码和送筛版本对应的公开投影完全相同。`selected` 和 `ref_receipts` 顺序均为观察、请求、检查，分别表示选入与 C 实收轮次。H 的实测和紧邻 C 改稿之间的同条件比较仅作事后诊断，不计同人 M。一次改稿可有多份可比观测，不能扩充样本数。
4. [评审复算](../p6_inquiry_live/review_inquiry.py)按卷重建匿名投影、逐字比对两侧材料与初卷、终卷，核查关键时点、共同见证、分歧和未决范围。评审根 records 下的 map.json 提供卷号与槽号对照，initial、final 两个子目录保留两份锁定原卷，source 保留复核原料，alignment.json 记录主持人逐项比对。原件和投票均留在本机私有目录。

`delivery.py` 的 choices 另外核每次实际提供的写入类型、选择、获批 H 的备选机制和反驳条件、C 所获投影与逐项交接。数字检索只辅助回原文核对，不能独立确认策略选择。对所有草稿另以本槽第一次本单原版为源码参照，核对实际改动及注册表同步，不给其他会话补计实测。交接计数按会话和实际选件去重，配对行则保留同一实测与不同稿的所有组合。
