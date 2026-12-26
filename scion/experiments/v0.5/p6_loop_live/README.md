# P6 两题八槽研究闭环诊断

[派发前约定](../../../docs/experiments/v0.5/v05-p6-loop-preregistration-20261226.md) · [选题与负控](loop_orders.md) · [匿名双评规则](rubric.md) · [当前状态](../../../docs/status/current-state.md)

本批已结束。先看[终态与双评](../../../docs/experiments/v0.5/v05-p6-loop-postrun-20261226.md)及[只读复算](#终态复算)。

## 启动记录

2026-12-26 北京时间，13:38:07 冻结，13:38:28 首槽启动，整批墙钟截止 21:38:28。运行树固定为提交 `3eaf9c2e` 的 1,048 份文件。启动时空闲 约 20.9 GiB。代理目录包含 `gpt-6.2-sol`，不生成的无效请求返回预期 400，凭据匹配。另计的一次真实工具请求成功，研究调用按每槽 144、整批 1,152 独立记账。均不从会话模型推断后端版本。

首槽澄湾配送 D 前七条 H 轨迹均成功。第一条与离线预览对齐，包括 267 份前序和 13 份当前源码。13:40:54 再核，前 25 条 H 请求均成功，可见范围和工具选项符合分配。已有 8 份公开观察记录，起点源码已留存。冻结审计复跑通过，含只读进度检查的离线测试共 36 项通过。以上仅是启动检查，不代表材料得到采用或已有判断。实时进度以现场清单为准。

## 现场只读检查

从仓库根目录按需查询，不发生成请求。运行中不复制、移走或整理工作树。不要重跑 prepare、freeze、run 或调度脚本。

```bash
tmux list-panes -t scion-v05-p6-loop-20261226 -F '#{session_name} dead=#{pane_dead} status=#{pane_dead_status} pid=#{pane_pid}'
/home/clawd/miniconda3/envs/claw/bin/python -B scion/experiments/v0.5/p6_loop_live/health_loop.py
```

- 运行目录为 `/home/clawd/research/scion-experiments/v05-p6-loop-sol62-20261226`，测前排错、分配和对照原件在同级 `v05-p6-loop-check-20261226`。冻结件在 `private/design`、`run-plan.json`、`operator/freeze.json`。[载体检查](launch_loop.py)的 audit 只适合测前核对。终态用下文只读复算，勿向队列再次派发。
- `operator/execution` 下先看 `health.json`、`batch-clock.json`、`active-slot.json` 和 `dispositions-progress.json`。活动槽的轨迹数可能少于已受理量。生成探针成功不代表代理一直可用。对照最新成功时间、窗口存活、可用空间、inode 和留存。脚本只报告已落盘事实，切槽期间读到不一致需稍后复核。
- 每槽 `NN.json` 与 `NN.source.json` 分别保留处置和捕获引用。已结算槽的可核调用与正式段单列，缺项看 issues，缺失的中间稿按原清单披露。未结算槽不算未运行。仅在 `results.json` 和 `batch-terminal.json` 对齐后核对剩余未运行与停因。出错不换样、不续跑。
- [调度脚本](dispatch_loop.sh)在终态后检查曝光，见 `operator/exposure-after.exit`、日志与 `private/postrun-exposure.json`。检查实际匹配、未识别与缺口。动态生成例仍有静态检查的局限。另核 `operator/dispatch.exit`、匿名包是否存在、八槽及失败是否齐全。进程退出本身不能证明这些条件。

## 终态双评

[制包器](packet_loop.py)先生成 `private/review/initial.json`。主持人只将规则和脱敏初评包给两位未参与的独立评审，不发仓库入口、分配表、题解或本页。两份初评均封存后，才对同一终态根用 `packet_loop.py ROOT --details` 另存复核包。核实实际送评树、最终稿与原件引用，保留未知和分歧。两份复核都封存后才按 `private/review/map.json` 解盲，逐题仅比较 B−A、C−B、D−C。共同支持须双方定位同一证据与行为。公开实测收益、原生正式处置与研究判断分别报告。零 P7 确认。

## 终态复算

[两阶段独立双评与复测报告](../../../docs/experiments/v0.5/v05-p6-loop-postrun-20261226.md)已完成。15:10:23 终态，532 次研究派发、八槽均送筛。上文为原派发时的操作记录。终态后源码树已有生成的缓存，启动时要求额外文件为零的 audit 不再适合。保留所有原件。用以下只读入口，不重复创建匿名包、派发或运行求解器。

```bash
set -eo pipefail
PY=/home/clawd/miniconda3/envs/claw/bin/python
A=scion/experiments/v0.5/p6_loop_live
R=/home/clawd/research/scion-experiments
L="$R/v05-p6-loop-sol62-20261226"
Z="$R/v05-p6-loop-review-20261226/records"
export PYTHONPATH="$L/source/scion:$L/source:$PWD/scion:$PWD"
"$PY" -B "$A/postrun_loop.py" | cmp - "$Z/verified.json"
"$PY" -B "$A/replay_loop.py" check | cmp - "$Z/replay.log"
export PYTHONPATH=scion:.
"$PY" -B "$A/check_records.py" | cmp - "$Z/checked-with-history.json"
"$PY" -B "$A/reconcile_loop.py" | cmp - "$Z/agreement.json"
"$PY" -B "$A/check_exports.py" | cmp - "$Z/exports-corrected.json"
```

[终态审计](postrun_loop.py)核对源码、计划、覆盖、当时的执行、实收与八份实际送筛树。[补核](check_records.py)核对原始进程、用量、已读历史原件、06 后续 H 的 54 次请求和全部 56 次复测的 runner 与 checker。[事后公开复测](replay-design.md)的设计与脚本副本同放在 records/replay 下。[逐票复算](reconcile_loop.py)按[同见证对账](aligned.json)计算界限。主持者核对引文，不由脚本推断自主性。records 下 initial、final 含两评各阶段原文、票和封存时刻。details.json、binding.json 与 supplement.txt 是同批复核材料。原映射在运行侧 private/review 内。评审材料仅供评测侧使用。

[交接声明与可见范围](../../../design/v0.5/v0.5-p6-handoff-clarity.md)另用工作区源码核验。[旧回复检查](check_exports.py)最初将有 origin_scope 的历史公共输入也当作共享本单输入，首次检查拒绝。按本次作用域更正后，14 次旧动作和下一次真实反馈全部相符。原批未重提交。另见[下一步设计](../../../design/v0.5/v0.5-p6-transfer-decision.md)。

## 工程回归

原终态工具与 P6 组合回归共 533 项通过，见 [focused2.log](/home/clawd/research/scion-experiments/v05-p6-loop-review-20261226/records/focused2.log)。第一次命令的用例路径错误未收集测试。补进程计量负例和 C 放弃后公开笔记两题六例后，初次 135 通过、6 失败。测试用的未绑定 H 基础快照没有动作 oneOf，改用无动作的 H 数据投影，另用实际会话读回原件。最终 [141 项通过](/home/clawd/research/scion-experiments/v05-p6-loop-review-20261226/records/handoff-extra-fixed.log)，两组回归有重叠。P7 单列[权限测量与回归](../p7_isolation_rehearsal/README.md)。

```bash
PYTHONPATH=scion:. /home/clawd/miniconda3/envs/claw/bin/python -B -m pytest -q -o addopts= -p no:cacheprovider \
  scion/experiments/v0.5/p6_loop_live/test_postrun_loop.py \
  scion/scion/tests/test_{p6_handoff_clarity,code_choice,research_continuity,public_research_sessions}.py
```

在空白父环境中合跑本目录、交接说明、候选环境和 I8 演练，[最终交叉检查 69 项通过](/home/clawd/research/scion-experiments/v05-p6-loop-review-20261226/records/final-crosscheck.log)。用例包括检出仍存在的文件访问冲突，不能解释成 P7 隔离已通过。
