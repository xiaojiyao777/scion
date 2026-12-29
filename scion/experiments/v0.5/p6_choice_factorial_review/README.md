# 八槽公开研究的对照计算

只在[两份终卷](../p6_choice_factorial/review.md)封存后使用。研究程序不导入此目录。判读阶段先核各盲号的初卷、终卷、原作者、条件版本、实收时点、动作与生效原件，再读取分组。主持人对账文件按盲号给出 run_ref、decisions、reason，有共同肯定项另列 witness。按 G、K、X、R、L 分别以 Y、N、?、NA 对账，不准用第三票消除冲突。对同链不同判断不取并集。缺证、分歧和未运行进入区间，明确无窗口只在全分配支持数贡献 0。

程序只复核各自原引、封存文件和语义判定能否被两票共同支持，不自动判断因果。见[计算](results.py)和[用例](test_results.py)。完成后从仓库根复算，ROOT 为本次实证目录，WORK 为本次独立评审目录。

```bash
E=scion/experiments/v0.5
export PYTHONPATH="$E/p7_research_custody:$E:scion:."
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m p6_choice_factorial_review.results "$ROOT" "$WORK" "$WORK/chair/adjudication.json"
```

每题各四格 00、10、01、11。N 的两个差固定 P 为 0、1。P 的两个差固定 N 为 0、1。简单双侧差按四个题内比较等权平均，交互按题列出。区间两端用未知分别贡献 0 或 1 计算，对差的减数取反方向。单格一条实际轨迹，不估计显著性，也不把四次比较当四份独立复制。

所有辅助行动也固定第一位 C 首个仍有选择的可提交窗口。immediate_export 要求第一轮即成功导出。measured 是实际测量，包括追测。both_received 限窗口内的两侧同条件请求与两侧实收，numeric_pair 还要双可行、一致。先前已量过基线的跨窗比较和其他稿另报。replacement 只计被接纳且语法树变化的改稿，还需人工核是否真有算法改变。abandon 和 export 看真实终止或导出。正式筛查输赢、开发测试失败和被 veto 强制修改都不能证明自主改判。

## 结算后复核

[本批结论](../../../docs/experiments/v0.5/v05-p6-choice-factorial-postrun-20261229.md)使用工作区的原件。下列命令只读比对，不调用研究模型或改写原票。第一步按冻结的计分程序重算，第二步为封卷后补的逐槽执行、物证和资源检查。末次公开索引的累计用量另报，不写回终态。

```bash
set -eo pipefail
E=scion/experiments/v0.5
F=$E/p6_choice_factorial
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$F:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
R=/home/clawd/research/scion-experiments
ROOT=$R/v05-p6-choice-factorial-sol62-20261229
WORK=$R/v05-p6-factorial-review-20261229
"$PY" -B -m p6_choice_factorial_review.results "$ROOT" "$WORK" "$WORK/chair/adjudication.json" | cmp - "$WORK/chair/estimates.json"
"$PY" -B -m p6_choice_factorial_review.replay | cmp - "$WORK/chair/replay.json"
```
