# 正式 P6 第三批分段执行终态

2026-12-21 北京时间 · [原预注册](../../../docs/experiments/v0.5/v05-p6-formal-renewal-preregistration-20261214.md) · [第 56 组前的操作修订](amendment.md) · [现场快照](/home/clawd/research/scion-experiments/v05-p6-renewal-operator-checks-20261221/terminal-snapshot.json)

12 月 26 日后续核对见[分段双评](review.md)、[观察及材料回读](observations.md)和[P7 全分配交接](../p7_renewal_audit/postrun.md)。以下保留 12 月 21 日的结算记录。

## 全部分配均有一次实际执行

[前段](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/execution/batch-terminal.json)在第 166 槽派发前人工停止，原处置表的 135 行未运行及中断原因保留。[后段](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/operator/execution/batch-terminal.json)独立执行原编号 166–300，于 12 月 21 日 04:32:58 结束，无共享停止。两段按原 run_ref 和顺序核对，交集为空，合计覆盖 100 个三臂组。四层各 25 组。两段执行合计从原起点至末槽退出约 149.70 小时，含等待与交接。没有重置批次时钟。

|执行段|已执行|达到四个正式阶段|单槽调用耗尽|研究调用|正式评价|有晋升的槽|
|---|---:|---:|---:|---:|---:|---:|
|前 55 组|165|149|16|5,597|627|66|
|后 45 组|135|120|15|4,425|516|47|
|总计|300|269|31|10,022|1,143|113|

[逐槽复算](/home/clawd/research/scion-experiments/v05-p6-renewal-operator-checks-20261221/ledger-audit.json)检查了命令、环境、计时、实际轨迹和指标原件。研究调用不含此前单列的预检。原生处置为 107 个 completed、162 个 no_candidate、31 个 resource_stop。31 个耗尽全部为诊断槽，其中 6 个在耗尽前已经晋升。因此共有 113 槽出现过正式晋升，未将资源停止改记为完成。保留全部无候选和失败，不补跑。

## 初步观察与边界

|原处理|研究调用|四阶段完成|单槽耗尽|正式晋升槽|
|---|---:|---:|---:|---:|
|A 无公开观察|2,930|93|7|39|
|B 公开观察|3,417|89|11|36|
|C 另可读取前序材料|3,675|87|13|38|

每臂 100 槽。开放研究 150 槽都完成了四阶段。诊断任务 150 槽有 31 槽耗尽，CVRP 20 槽，Warehouse 11 槽。正式晋升只描述各槽内求解器的处置。评估公开观察和前序材料作用仍须双评同一条最早可核验研究结论，按原规则报告 B−A、C−B 和不确定性，保留分段差异与中断。不能据此宣称原预注册无中断完成或独立算法收益成立。

## 留存和评审准备

[来源与正式绑定核对](/home/clawd/research/scion-experiments/v05-p6-renewal-operator-checks-20261221/retention-audit.txt)覆盖 72 个正式实例、1,143 份指标和 13,474 条两侧路径，未见错配。300 个起点和终态冠军分别与其捕获副本一致，冷存部分按卷及逐文件清单核对，在线部分按文件字节摘要核对。60 槽有 61 处中间候选工作区缺口，末次处置为放弃 56 处、继续探索 5 处（原 79、80、149、182、251）。20 处能关联到 P4 树，41 处无此索引。无晋升工作区缺口。保留原缺失标记，不用其他路径副本替代实际证据。

291 卷均与清单一致。首次还原因[文件仍在使用](/home/clawd/research/scion-experiments/v05-p6-renewal-operator-checks-20261221/restore-first-attempt.txt)受到保护，待并发读取结束后串行重查。已按原工具复原并校验[前段 256 棵](/home/clawd/research/scion-experiments/v05-p6-renewal-operator-checks-20261221/review-trees-first-recheck.json)和[后段 227 棵](/home/clawd/research/scion-experiments/v05-p6-renewal-operator-checks-20261221/review-trees-second.json)公开评审树。前段复查中有 126 棵已在原位置，其余 130 棵随后恢复。全部卷保留，未解包无关候选。

评测侧已核对原盲号与两段 300 个实际路径的一一对应。原渲染器只接受单一 300 行研究根，直接读取前段会把后 135 槽错误计为未运行。后续须先验证两段盲包的原件定位与遮罩，操作端映射不得交给评审。独立双评、语义对账和正式分析尚未完成。[P7 六个预留槽](../p7_renewal_audit/README.md)仍有四项可提名，另两项不补位。历史 268 条缺证继续单列，尚未启动独立确认。
