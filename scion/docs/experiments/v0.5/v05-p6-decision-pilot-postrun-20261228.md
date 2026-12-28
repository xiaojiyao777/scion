# P6 公开 pilot 终态与双评核验

2026-12-28 北京时间 · [冻结与启动](v05-p6-decision-pilot-launch-20261228.md) · [判据](../../../experiments/v0.5/p6_decision_pilot/review.md) · [完整评审报告，原文使用 UTC](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/final-report.md)

**24 槽全部结算，自动双评已封卷。** 两人对最早合格判断的共同支持为 23/24。对首次判断以后由实测促成解释修正、进而改变行动的严格链，共同支持为 0/24。E3、E4 维持原状态。

## 执行与留存

- [研究终态](/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228/operator/execution/batch-terminal.json)从 08:06:53 到 15:34:18，历时 7 小时 27 分 25 秒。22 槽正常完成，05、06 均在 48/48 次时触发单槽调用上限，分别完成 3 和 2 个正式阶段。05 已有晋升。未运行 0，未触发整批停止。两槽原结果均保留，不重启、不补位。
- [逐槽账](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/budget.md)核得 828/2,880 次研究调用，另一次探针。828 份轨迹均为 gpt-6.2-sol 且返回成功，计数与原生双终态一致。正式阶段 93/96，含筛选 66、验证 15、冻结 12。23:05 只读模型目录返回 HTTP 200，仍列有目标模型，未追加生成探针。
- [留存核验](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/retention-check.json)包含 4,666 次隔离求解、48 份执行中候选和 78 棵槽末留存树。另核对 72 份正式输入、1,069 份运行源码和隔离执行副本。15、16、20、21 槽各一棵候选原目录已按流程清理，均有捕获副本和请求映射，已无法与原目录再比对。
- 研究根占约 2.05 GiB，评审目录约 63 MiB。23:05 同卷可用约 8.10 GiB，约 2,932 万个空闲 inode。全批没有空间预警或留存故障。原件和评审包同卷，未做独立备份。

## 自动交接与结论

15:36:21 [盲卷就绪](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/ready.json)，24 卷共 5,622 个映射成员。15:37:46 启动主持任务，16:07:04 [退出码 0，无缺件](/home/clawd/research/scion-experiments/v05-p6-decision-preflight-20261228/chair-exit.json)。两位评审分别校准后独立提交两份主表、两份附页。使用相同基础模型的独立上下文，两人均猜中 24/24 个处理臂，盲法有限。四份封卷与各自交卷相符。按原件重新执行[主表审计](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/audit.json)、[附页引文核对](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/decisions.json)和[样本规划](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/pilot.json)，结果与封存输出一致。无须重新制卷或派评。

- 两人各自对 24 槽都给出合格判断。槽 09 的两份初评引用了不同判断，按约定主分记 0，规划记未知。23 条共同判断中，22 条在首次 H 会话已表达。
- 54 次开发测试都交付了结果。48 次被接受的 ready 中，47 次在收到通过结果的同一轮发出。两人均未确认有先修正解释、再据此改变行动的完整链。29 次后续 H 中，8 次有旧会话材料可读，3 次读了正文，2 次影响实现。这些实现调整不能计入严格改判。
- 仅按原主分计算。两项对照已知不一致均为 0，B−A 在 CVRP 开放层有一对未知。按未知取不一致，最小共同 m 为 21，规划半宽约 0.1983、0.1869。**252 槽仅为本次公式的保守规划上界**，对应 30,240 次调用和 315 小时串行上限。正式研究尚未启动，须另核终点区分力、盲法、题族、资源和独立保留条件。
