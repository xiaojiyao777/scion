# 正式 P6 原 166–300 槽的独立执行段

[12 月 26 日分段双评与 P7 交接结果](../../../docs/experiments/v0.5/v05-p6-formal-renewal-postrun-20261226.md)已封存，保留原中断和四项独立性未验证记录。

[12 月 21 日终态和留存核验](terminal.md)已确认两段全部结算，双评所需公开树已恢复。以下为启动记录。

2026-12-19 北京时间 · [操作修订](amendment.md) · [原先的额度等待](../p6_renewal_audit/README.md) · [后段目录](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219)

## 交接与验证

- 原计划第 1–165 槽组成 55 个完整三臂组。13:43:30 原进程按用户确认的 operator_interrupt [结束](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/execution/batch-terminal.json)，退出码 0。原始 300 行[处置表](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/execution/results.json)包含 62 个完成、87 个无候选、16 个局部资源停止、135 个未运行。已结算 5,597 次研究调用、627 个正式阶段。原第 166 槽没有进入 campaign，未重复派发。此前等待、鉴权错误和 31 处捕获缺口保留。
- 停止前已冻结[后段计划](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/run-plan.json)和[操作参数](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/operator/amendment.json)。对应组 56–100，段内编号加 165 得到原号。原 run_ref、顺序、预算、题目及起点不变。原有 4,678,385,664 字节盲包估计继续计入保护。首组需 25 GiB，准入时可用 35.32 GiB。原总截止为 12 月 30 日 13:50:54，后段执行不增加 375 小时总预算。
- 13:43:43 [官方用量](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/operator/usage-before-segment.json)主窗七天，余量 99%，副窗为空。目录与空请求路由通过，无新增生成探针。13:43:53 [原第 166 槽通过准入](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/operator/execution/01.quota-1.json)。原生段内相对计时含预检起点差异，其内部截止晚约 0.027 秒，所有实际启动、等待和子进程均受较早的原截止限制。13:44:28 [首次检查](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/operator/initial-health.json)前八次 gpt-6.2-sol 请求均成功，真实响应已更新缓存，主、副窗余量分别为 99%、100%。不由此推断后续可用调用总量或研究结论。
- 最初离线核对发现旧候选策略与生效的冷存策略说明不同，已按原载体的 live_settings 对照。一次模拟停批测试因样例混用两条时钟提前报告墙钟耗尽，已统一模拟时钟。第 166 槽派发前，后段测试及原准入、原载体回归合计 102 项通过。原 16 份执行依赖、64 份冻结文件、72 份正式实例和原分配核验通过。没有修改原载体和研究源码。

## 现场核对

在仓库根执行下列只读检查。先看后段进程，再看两份终态、活动槽的实际轨迹和最近成功。原队列已结束，不能重启。后段原生停止标志为后段目录下的 `operator/execution/stop-batch`。

~~~bash
tmux list-panes -a -F '#{session_name} dead=#{pane_dead} status=#{pane_dead_status} pid=#{pane_pid}' | grep -E 'scion-v05-p6-(renewal|segment)-'
/home/clawd/miniconda3/envs/claw/bin/python -B scion/experiments/v0.5/p6_segment/health_segment.py
~~~

在后段终态之前不复原前后两段。后段结束后分别核对清单和空闲空间。先用 [cold.py](../p6_renewal/cold.py) 的 `--all-reviews` 复原前段公开树，再用 [segment_cold.py](segment_cold.py) 的 `--all-reviews` 复原后段公开树。保留原两份处置，按原编号和 run_ref 核对每槽是否实际运行。分别记录两段结果，合看 300 行时说明中断与供给变化。双评、敏感性和 P7 仍按[原验收边界](amendment.md#分析边界)执行。
