# 八槽公开研究选择诊断

按[设计](design.md)和[独立评审规则](review.md)，交叉开关 N 与 P。每个题族一张订单，每格一个新 campaign。两类题各自的四格共用完全相同的题面、订单、基线代码和公开权限。冻结时采用[岚浦整体地址分配](cvrp/layout.md)以及[榕浦仓](warehouse/README.md)。[两次失败](cvrp/README.md)和改题理由同时保留。局部位移机制未获支持，整体分配另立问题且复用同批客户，不能把三个公开校准当作三个独立样本。只交付各自的 A。订单是有意选择能容纳不同结果的公开题，不估计典型订单中的发生率。

## 实际绑定

原生源码固定于 a975c07e。沿用已演练的 [inquiry](../p6_inquiry_live/execution.py) 串行执行、额度核对、源树留存、停批和子进程回收。独立加载该脚本和[预算模块](../p6_transfer_pilot/limits)，仅在本批副本绑定八行、限制、配置和可见性检查。prior 表示一张独立输入、无库导入。每个位置都从同题同一棵初树开始。正式阶段为原 P6 公开筛查，仍使用原定 25 和 47 项分割，沿用可写、同属主、逐测试挂载未完整记录的证据限制。保留原始 P4、P6 资料，无 P7 资格。

离线题侧总计配送 24、仓配 8 次主体与检查，其中 16 次配送属于失败的原局部设计。第二次八槽脚本另用旧公开输入，24 次主体与检查，2 段隔离首筛。脚本代替模型，不访问代理。它们均不占用真实八槽。脚本验证脚本路径、权限、配对嵌套页与手工读取、私有附言回显、弃稿后 H 不见附言和两种终局。独立核对每行原生投影、交付原件和终态。正式研究前比对 Git 版本、可执行树、每份输入、脚本演练、题侧实物和已知历史，原地按字节复核。执行中每次派发和结算检查静态文件。

## 操作

仓库根执行。仅可针对这一次已授权的空目录准备和启动。原始准备资料和失败均不覆盖。成功、失败或外部停止之后不得用这些命令续派。

```bash
E=scion/experiments/v0.5
F=$E/p6_choice_factorial
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$F:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
"$PY" -B -m pytest -q -p no:cacheprovider "$F"
bash "$F/driver.sh" --prepare
bash "$F/driver.sh" --run
```

- [离线目录](/home/clawd/research/scion-experiments/v05-p6-factorial-stage-20261229) 下 carrier01 是中断的旧单演练。第 7 槽结算时评审文件发生改动，触发程序漂移硬停，第 8 槽未运行，原件全留。carrier02 为重新固定评审文件后的全表演练。address01 是独立的整体分配校准。frozen 保存实际研究执行程序、预算、分配、预检结果及对应源码。操作者可在启动前以只读 `preflight_choice.check()` 对照。
- [实证目录](/home/clawd/research/scion-experiments/v05-p6-choice-factorial-sol62-20261229) 下 operator/execution 保存一次供给检查、进度、各位置结算、results.json 与 batch-terminal.json。读取 `carrier.native.snapshot(carrier.ROOT)` 了解进度。批次完成后，先按每行记录核实，再按评审规则给[独立两卷](/home/clawd/research/scion-experiments/v05-p6-factorial-review-20261229)。提取异常保留缺证，不静默填否。不把原始日志或凭据提交 Git。
