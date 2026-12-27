# P6 两类问题新订单的单项机制诊断

[分组与归因](design.md) · [订单和可区分性](orders.md) · [资源和停止规则](limits.md) · [两阶段独立双评](rubric.md)

从仓库根目录复核。执行器只接受一次未启动的全新分配。运行后禁止重派、续跑或补探针。实验根与演练根分别为本机 `/home/clawd/research/scion-experiments/v05-p6-inquiry-sol62-20261227` 与 `/home/clawd/research/scion-experiments/v05-p6-inquiry-check-20261227`。研究者只见运行源码、当前题包和获准投影。这里的脚本与评审不进入运行源码。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
E=scion/experiments/v0.5
N=$E/p6_inquiry_live
L=$E/p6_transfer_live
A=$E/p6_transfer_pilot
export PYTHONPATH="$N:$L:$A:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
"$PY" -B -m pytest -q -o addopts= --tb=short -p no:cacheprovider "$N" "$L/test_capture.py" "$L/test_health.py" "$L/test_retention.py" "$L/test_supervisor.py" "$A/limits"
"$PY" -B -c 'from freeze_inquiry import rehearsal; print(rehearsal())'
bash "$N/driver.sh" --status
```

1. [计划](inquiry_plan.py)按指定运行提交导出源码。复用前批问题、环境、协议和限额模板，重建本轮开关、预算、单张输入和前序路径。当前订单地址在各槽相同。导入后须按来源与正文区分。
2. [演练](exercise.py)只允许独立检查目录。真实 CLI 使用离线脚本回复，真实执行公开求解与独立检查。前两槽走开发测试及隔离首筛，其余槽走放弃和结案。匹配槽另用交接条件实跑 base，公开判断槽区分普通笔记和放弃同时发表。本轮不以预编脚本证明研究自主性。
3. [冻结](freeze_inquiry.py)对归档代码、原件、两题真实协议和已知历史做复核。准备单独生成一次，原表优先保存，生成后核回四张目标输入，若失败不替换。准备记录中的零次派发仅表示启动前状态。启动检查再次核对源码、预算、演练、题面、条件、全部命令和权限。实际执行时密钥只由运行程序临时加载。
4. [运行](execution.py)只按冻结顺序串行。先看 `operator/execution/batch-terminal.json` 与 `results.json`，再查每槽明细及双终态、计量和材料。运行中的进度不作为闭环判定。若停批，保留全部处置和未运行位置。
5. 两阶段复核流程见[评审指引](rubric.md)。评审根为同级 `v05-p6-inquiry-review-20261227`。两评须分开新建上下文，只接触已发布的匿名卷与本侧规则。初卷封存后才能出复核包，两份终卷封存后主持人逐项对齐并复算。未读到的检查、不同人的判断、后验解释不得补成同一条研究链。

[全分配复算](review_closeout.py)在终态后使用上述环境。演练参数为 `--rehearsal`，真实终态参数为 `--study`。程序只读核对原始账、正式执行清单、存留树、可见项、已删版本标注和未运行后缀。若出现停批，问题槽独列，不能利用事后恢复改变其原始处置。两阶段评审仍保留全部已启动槽。

```bash
"$PY" -B "$N/review_closeout.py" --study
```
