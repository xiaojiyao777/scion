# 正式 P6 第三批的六个 P7 预留槽

2026-12-15 北京时间 · [第三批预注册](../../../docs/experiments/v0.5/v05-p6-formal-renewal-preregistration-20261214.md) · [P7 人口及预算](../../../docs/experiments/v0.5/v05-p7-private-confirmation-freeze-20261201.md) · [提名规则](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md) · [逐槽复核原件][audit]

12 月 26 日更新见[全量交接、历史复核与四项未运行处置](postrun.md)。以下保留 12 月 15 日的现场记录。

## 已结算的预留行

从[原始分配][plan]复算每题第一个开放组，六行与[预留清单][reserved]逐项一致。只读取这六行的结算和评测证据。P6 其余行和过程双评尚待全批收尾。未调用模型、求解器、确认面板或固定漏斗，没有检验算法收益。

|槽|问题|已执行的正式阶段|实例两侧解析条数|原生提名核对|
|---|---|---|---:|---|
|4|Warehouse|初筛、验证、冻结，晋升后又一次初筛|44|可提名 v2|
|5|Warehouse|初筛、扩样初筛、新候选初筛、验证|64|无晋升|
|6|Warehouse|初筛、验证、冻结，放弃后另一次初筛|44|无晋升|
|10、11、12|CVRP|各自初筛、扩样初筛、验证、冻结|各 58|三行各可提名 v2|

六行均用了四个正式阶段。共九条候选路径，六条在进入时的剩余预算可覆盖最短晋升路径。后续三条进入时分别仅剩 1、2、1 个阶段，均少于 Warehouse 最短的三个阶段。逐槽核对 24 份正式指标，326 条候选侧或比较侧解析均指向测前绑定的只读文件，当前字节与测前一致。这一计数包含重复经过的实例，不含独立确认。第 6 槽已放弃的第一个工作区在原始留存清单记为缺失，原始处置保留。其正式实例在外部持久路径上仍可核验。

四项提名均经本批冻结的 `p7_confirmation_audit.nomination` 复核。逐项校验原生终态、起点及终态副本、正式评价时的工作区、Contract、Verification、canary、Protocol 和 Decision。按原生完整源码口径逐文件对照，忽略字节码和测试缓存。固定入口的文件差异与可编辑范围静态检查均通过。

- 第 4 槽以同槽完整 Warehouse 起点的 406 个源码及配套文件为基线。`operators/destroy_rebuild.py` 和 `registry.yaml` 有变化。标准注册表导出字节复算通过。后续固定计划须显式写入 `--allow-stock-registry-export` 并保留两项完整差异。
- 第 10–12 槽分别与各自 103 个文件的完整 CVRP 起点比较。三行均仅改变 `policies/baseline_modules/local_search.py`。CVRP 原始 B0 的独立收益仍待另行检验。
- 第 5、6 槽没有确认对象，不补位。若其余四行全部通过后续独立性和入口检查，按原表最多 608 个配对、1,216 个求解子进程、25,920 秒外层墙钟，零生成。此处只复算上界。

## 旧批 268 条缺证涉及多少次使用

[首批缺证表][old]以已被清理的候选侧路径去重，268 行引用了 47 份不同的代表性原始指标。按这 15 个 Warehouse 工作区回到对应 campaign 的原始步骤，再核对同一工作区的全部正式指标，找到 **52 份**，对应 322 次阶段内路径使用及 866 条配对记录。初筛、验证、冻结分别有 100、170、52 次路径使用。214 条路径出现一次，54 条出现两次。新增的五份指标没有引入新的缺失路径。

15 条分支在这些工作区最后的 Decision 均为放弃。原目录、操作端副本和直接关联该工作区的留存记录仍未提供缺失字节。每次使用均能核对另一侧文件与计划输入一致，但原候选目录在执行时可写。工作区放弃、同一路径再次使用和可读的比较侧文件都无法还原原候选当时读取的内容。因此两问题独立性仍为 `unverified`。后续若找到当时原件或原生关联的副本，须核对全部重复使用和时序。另一次求解不能补出这些证据。

**下一步**待正式 P6 全批终态，按[冷存说明](../p6_renewal/cold.md)核对留存，完成全分配交接、独立双评和实际可见与使用记录复核。再核对私有人口独立性、预算及固定入口。缺证继续单列，不能将当前六行审计充作全量交接或独立确认。

## 离线复算

在原主机仓库根目录运行。冻结研究目录保持只读。复算通过时标准输出与独立存放的结果相同。合成测试覆盖配组替换、两侧解析、只读及字节核对、发现新副本时拒绝沿用旧缺证结论。

```bash
set -eo pipefail
PY=/home/clawd/miniconda3/envs/claw/bin/python
R=/home/clawd/research/scion-experiments
Q="$R/v05-p6-formal-renewal-sol62-20261214"
D=scion/experiments/v0.5/p7_renewal_audit
export PYTHONPATH="$Q/source/scion:$Q/source"
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$D"
"$PY" -B "$D/audit.py" | cmp - "$R/v05-p7-renewal-reservations-20261215/audit.json"
```

[audit]: /home/clawd/research/scion-experiments/v05-p7-renewal-reservations-20261215/audit.json
[plan]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/run-plan.json
[reserved]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/p7-preallocation.json
[old]: /home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/p7-exposure-postrun/unresolved-endpoint-proof-audit.json
