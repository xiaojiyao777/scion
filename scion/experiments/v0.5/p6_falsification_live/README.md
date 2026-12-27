# P6 自主反证与判断传播

[完整分配](design.md) · [配送校准及落选单](cvrp/README.md) · [装载校准](warehouse/README.md) · [选材与权限](pair.md) · [预算和停止](limits.md) · [双评](rubric.md)

每类问题均比较两位普通研究者与两位仅获一般反证提示的研究者。可选匹配和放弃时发表在各位置都开启。先审计八位作者中每个 C 真实获得的机会。每个合格来源在同一后继新单上做一对独立研究，可见、隐藏两侧共用所有其他公开材料。未达条件的两个位置保留，不改为其他任务。

## 运行边界

[分配生成](study.py)沿用上一批隔离 CLI、模型和公开预算模板，覆盖全部题面、题包、权限、运行位置和导入路径。以 b3823fad 为运行基线，验证与存档模板取用的 9a10516f 在三处运行子树逐文件一致。[执行器](carrier.py)复用已验的专用子进程回收、实时候选预留、共享代理停批、逐次计量、可见性与逐格留存核对。仅当真实原件存在时创建新的 [P4 导入包](pair.py)。只向运行程序交付对应的导入包，评测者在 [audit.py](audit.py) 逐件确认新地址后才沿原始库解析来源。

[准备检查](preflight.py)包括分配、Git 源码、问题、正式套件和预算、已知公开记录的内容比对、完整脚本演练、四单校准及失败。演练脚本使用已曝光的旧开发单，按本批新分配走本地真实 CLI，模型回复由脚本提供，代理为无效地址。演练的脚本行为和真实研究分别计量。两张新作者单及两张后继单仅在独立评测侧提前校准，不给研究者任何参考结果。全历史无重合未证。

## 只读核查

在仓库根使用以下环境。启动命令和 --prepare 只供全新、一次性的预分配，运行或终态后禁止再次派发。正式队列运行时勿修改本目录、执行器依赖、冻结件或原始记录。

```bash
E=scion/experiments/v0.5
X="$E/p6_falsification_live"
export PYTHONPATH="$X:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
PY=/home/clawd/miniconda3/envs/claw/bin/python
bash "$X/driver.sh" --status
```

[本机执行记录](/home/clawd/research/scion-experiments/v05-p6-falsification-sol62-20261227/operator/execution)的 start、route、health、逐位置明细、results 和 batch-terminal 分开保留。检查 execution_stop 和 conditional_schedule_complete 及全部 16 行。老版 tally 按固定 16 位且仅允许尾部未运行汇总，若条件位置空缺，会报 allocation_incomplete 或 allocation_incomplete_or_reordered，须结合选材依据和实际停因核查。无条件跳过时要求原生 complete。条件跳过时原生 incomplete 原样报告，不得宣称执行了全部 16 位。进程退出和请求数量不能代替终态。

在终态后执行 `"$PY" -B "$X/audit.py" --study` 核对实际派发、未执行位置、发表分母和导入。按[两阶段命令](rubric.md)为每位新评审单独制包。研究结果与评价材料分开留存，不执行轨迹内代码，不从审计区补写理由。选择表若因停批未生成，仍保留已开始的作者与原生记录。不得在评审阶段回填或重启未运行项。原表资格缺失时报告无法估计接收效应。
