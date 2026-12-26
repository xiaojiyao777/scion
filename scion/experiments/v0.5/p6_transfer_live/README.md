# 四前序与八后继的串行执行

本目录只负责[已准备批次](../../../docs/experiments/v0.5/v05-p6-transfer-pilot-preparation-20261226.md)的运行和留存。研究规则见[配对设计](../p6_transfer_pilot/design.md)、[资源和停批](../p6_transfer_pilot/limits/design.md)、[保管核对](../p7_research_custody/README.md)。不重建分配，不改冻结源码和材料，不产生 P7 提名。

## 运行约定

1. 在占用任何生成额度前读回冻结全表，核对运行源码、模型、预算、公开配置、I9、权属和两次演练。使用原有代理凭据来源，不经命令行传值。只允许一次独占创建 operator。原件和进度分存，运行中或终态后拒绝再次启动。
2. 全批单调时钟从探针前起算，路由、保全和槽间核对一并计入。先做零生成的路由和模型检查。通过后至多发一次工具探针，失去探针证据按已消耗一次计。严格按原 argv 和最小环境逐槽启动，不改用备用通道、模型或重发。前序关闭时核对完整索引与原件，导入前重新核对，普通空库可以延续。
3. 显式停止文件、INT、TERM、HUP、空间或 inode 保护线、批次或本槽硬截止进入同一停止流程。停止后不派新槽。单独的进程管理器回收本次命令及离开原进程组的子孙，保留真实退出码和清理用时。若管理器失联，不能证明未派发的槽计入已启动上界。
4. 所有运行材料在原位保留。每槽结算对照原生双终态、轨迹、公开动作、资源、源码和隔离执行原件。保留被拒、无候选、耗尽、退化以及中断前已完成的事实。结算或保全失败也停批。只在完整结算后进入下一项。最后一次性写全 12 项处置，随后发布批次终态。程序未写终态时不得按进程退出推断完成。
5. 启动前用临时目录中的替身和真实子进程验证中断、孤儿及派生进程、硬截止、保护线、探针失败、停后未派发、缺证和正常结案。核回已封存演练的两题候选树与无候选路径，验证缺件确实能阻止后续派发。脚本数据不进入研究或模型成绩。

## 操作与证据

从仓库根执行。使用 Python 3.12、最小环境和 077 权限掩码。测试目录与真实运行目录完全分离。

```bash
L=scion/experiments/v0.5/p6_transfer_live
A=scion/experiments/v0.5/p6_transfer_pilot
I=scion/experiments/v0.5/p7_research_custody
PY=/home/clawd/miniconda3/envs/claw/bin/python
PYTHONPATH="$L:$A:$I:scion:." "$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$L" "$A" "$I"
bash "$L/driver.sh" --status
```

- [状态摘要](status.py)仅读全表、控制记录与最后一条轨迹的状态字段。无终态时另核 PID、活跃槽与最后写入时间。轨迹文件数不能代替物理调用账。不要从尚未结算推断未运行。运行中不修改执行器、冻结脚本或原树。
- [脚本演练](rehearse.py)由 driver.sh 的 `--rehearse` 加全新 carrier 名称执行。固定为演练数据、无效本地地址、假探针和脚本回包，成本表是模拟值。真实的 `--run` 仅供本批单次获准启动，**不能重放**。启动后不要再用 freeze.py。启动前快照保持 prepared，实际进展以 [operator/execution](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226/operator/execution) 为准。
- [执行器](launch.py)按 `start.json` 的单调时钟截止时间控制全批。[管理进程](supervisor.py)先独立接管子孙，进程管理器意外死亡则由专用控制器接管。需要人工停批时只在获准后向控制器发 TERM 或在 execution 下创建 `stop-batch`。这会终止整个批次。控制器本身意外被杀可能无法写终态，须另核孤儿和未结算的真实暴露。
- [预留副本](capture.py)从首次隔离请求核工作区，记录实际候选和对应请求序号。退出后重新核对目录、请求和副本。过快清理导致未能保全的工作区记缺证并停批。副本位于 `operator/observed-workspaces`，不能倒填 P4 或用作已接受版本。[留存复核](retention.py)另外比对幸存工作区、P4 原件和投影、交接、可见请求、计量及隔离清单。原生 Verification 早先局部拒绝的实跑按时间顺序单列，不以最后送筛版本覆盖。
- 每槽 NN.json 分开保存原生状态、停因、上界、预留副本与退出后复核。批后核 `results.json` 的全表和 `batch-terminal.json`，再按[保管复核](../p7_research_custody/README.md)及[预定的分析单元](../p6_transfer_pilot/design.md)判读。未运行后缀不替补。
