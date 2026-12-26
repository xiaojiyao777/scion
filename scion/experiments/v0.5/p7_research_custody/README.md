# I9e 研究曝光与保管复核

2026-12-26 北京时间 · [事前设计](design.md) · [前瞻隔离约定](../../../design/v0.5/v0.5-p7-prospective-isolation.md) · [I9 入口报告](../../../docs/experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md) · [下一批公开诊断设计](../p6_transfer_pilot/design.md)

**已核回两组演练的 44 和 76 次隔离正式求解。全程保管仍为 `unverified`。** 两组都是脚本驱动的真实 CLI 演练。没有调用真实研究模型、启动确认、取得外部随机输入或读取独立确认面板。该工具只做离线复核。旧提名和 268 条历史缺证沿用[原结论](../p7_renewal_audit/postrun.md)。

## 正式调用逐次核查

按[旧演练的六个指定目录](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/evidence)、[补充首筛的原始终态](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/formal01/private/cli.json)分别结算。各类调用均以进程计，成对的两侧各计一次。同一个 Verification 输入同 seed 重跑两次，原件和成本都计两次。墙钟为各次 total_wall_seconds 之和，含装配清理。CPU 为沙箱内计量。两列均不含 pytest、其他研发时间和父进程全部成本。

|路径|Verification 求解|配对 canary 求解|筛选求解|墙钟秒|CPU 秒|终态与限度|
|---|---:|---:|---:|---:|---:|---|
|I9 研究 CLI 两题|4|4|4|8.54|8.13|各筛一对，完成一轮|
|I9 固定入口两题|0|4|16|14.39|13.32|各扩筛四对，均 NOT_CONFIRMED。两项 retained 均未开放|
|I9 材料脚本两题|4|4|4|8.55|8.16|各筛一对。其后两次模拟 provider 故障均保留，blocked_infra|
|formal01 配送 01|2|2|40|191.05|185.29|20 对有效，expand_screening，达到一阶段上限|
|formal01 装载 04|2|6|24|92.25|81.16|12 对有效，continue_explore，达到一阶段上限|

[工具](custody.py)从冻结 split、seed、协议选例与动作、Verification canary、固定入口奇偶顺序、原生终态指向的 metrics 生成期望。比较两侧工作区、路径解析、编号、请求、字节、依赖列表、资源限制、启动、返回与实耗。首筛逐格核时间范围与两侧顺序。固定入口另核计数、额度和实际 AB/BA 顺序。44/44 和 76/76 均无漏号、额外执行或逐次差异，分别留有 50,319,842 和 43,288,577 字节的捕获量计数。两组可核完整树分别合计 424 和 1,024 个文件位置，忽略生成缓存。研究侧核对与原树的差异集合和提交源码，自动更新的 registry.yaml 核对变更路径，逐次清单本身不含该文件的执行时字节。

- 旧 CLI、材料四个研究目录共核回 8 项正式套件路径、12 项回归输入和 4 项开发输入。Warehouse 的五个回归位置确实是同一开发例副本。两项材料目录另核 6 次公开主体和 checker、4 份开发测试输入、2 份交接、379 份延续副本和 706 条会话索引引用。模拟后继 H 的完整提示未落盘，该项未证。
- 补充首筛只分配 01、04。其余 10 项为该演练未分配，全部保留计划可达量。两条已运行行另核两份实际开发测试支撑副本、23 轮脚本与原生请求响应、2 次公开主体与 checker、2 份交接和 190 份延续副本。没有据此认定后续阶段放行或算法收益。

## 十二槽实际可见范围

[完整演练 dry03](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/dry03/private/cli.json)和 formal01 使用相同分配规则。全部 12 个位置各列正式 split 四组、测试和当前公开订单。配送每槽 25 项，装载每槽 47 项，重复计 432 个位置，涉及 72 份原始输入。V3/V4 套件 24 个路径，回归支撑 36 个位置，开发支撑 12 个位置，另有 12 个 Verification canary 位置。每个工作树 data/ 下的 JSON 或 VRP 文件按路径计数，包括同一张订单和正式支撑的多重用途，不能将各列相加作为不同实例数。每槽列为未分配独立确认，4 个后继计划导入本组前序，其余无此权限。历史内容重合另见[评测侧工具](../p6_transfer_pilot/exposure_check.py)。

- dry03 全部 12 槽在 C 放弃后由 H 结束，零正式求解。核回 208 轮脚本与原生请求的系统块、结构化上下文、用户提示、工具名与结构、响应。各槽实际可见订单 36 份，主体与 checker 各 36 次。每次公开观察可见本槽全部订单，因此有 132 份观察目录中的订单副本。12 份交接、1,220 份延续副本（其中导入 164 份）按原件核回。2,512 条索引引用包含重复可见，不能推断每次都已阅读。
- [dry01](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/dry01/runs/slot-01/status.json) 的首个公开求解记录 SUBJECT_ERROR，未启动 checker。[dry02](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226/dry02/runs/slot-01/status.json) 已完成一次主体和 checker，脚本读取返回字段失败，留有 3 条原生轨迹。两次都在槽 01 以 PROPOSAL_UNEXPECTED_FAILURE 中止，均缺完整结算。另 11 个计划位置各保留“无执行证据”，不能从缺目录推断正式 not_run。

## 账户和仍缺的证据

对上述八个正式目录只读检查当前所有者及模式。核查进程、算法根、formal_execution 和 120 份执行输入副本的所有者 UID 均为 1001。八个 formal_execution 目录均为 0700，120 份输入均为 0600，所有者有写权限。同一宿主账户内的研究和评测目录没有凭此实现跨账户拒读。没有变更系统、账户或权限，没有尝试访问私有材料。这个观察既不能证明历史进程实际读取过额外输入，也不能说明所有进程在同一命名空间。

1. 套件、依赖路径和当前字节可核，不具备各次正式 pytest 启动时的完整挂载原件、访问事件和完整成本。可写宿主文件在两个时点之间被换回同样内容的情形，事后对账无法排除。
2. 没有实际双账户的正反对照，也没有覆盖测前、封板、所有求解与未运行位置、最终披露的连续访问日志。能核对已保存的请求及已知标记，不能证明未记录的读取或所有间接投影不存在。
3. 这批没有预留提名、外部随机渠道、双块共同封存或披露流程。全批锁定、独立来源、实际保管与授权仍须另行核验。旧目录不能据此补测。无论计数是否吻合，工具均保留 `admission=false`、`effect=untested`。

研究目录可能同时有 [V8 诊断](../../../scion/verification/nondeterminism.py) 和正式指标。只将 metrics 直属、普通单链接、名称为 `v8_failure_数字.json` 且内容符合诊断字段的 JSON 单列在 `v8_diagnostics`，并保留失败提示。零正式轮仍需零阶段指标，一轮恰需一份匹配指标。诊断文件不能证明早先尝试的执行次数。若早先拒绝另留下求解记录，本工具仍报额外执行，须逐次另核。固定入口没有此例外。

## 只读复算

在仓库根运行，使用原绝对路径。工具只读指定证据，不启动 CLI、求解器或模型。plan 返回 0 仅说明计划检查通过。script、formal、rehearsal 和 pilot 即使无机械差异，也因全程保管未证返回 2。返回 1 表示记录缺失或对账异常。逐行检查 issues、gaps 和 failed_ordinals。后续真实诊断若按同一布局封存，可用 pilot 模式核对原生 results、batch-terminal 和计划。只支持指定单轮、指定两个问题和固定扩筛演练，额外阶段、执行中断、隐去的中间树或不能归属的求解需另查，不能当作成功。

```bash
export PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p7_research_custody
R=/home/clawd/research/scion-experiments
S="$R/v05-p6-transfer-pilot-check-20261226"
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$D"
"$PY" -B "$D/custody.py" plan "$S/dry03"
"$PY" -B "$D/custody.py" rehearsal "$R/v05-i9-offline-20261226/evidence"
"$PY" -B "$D/custody.py" script "$S/dry03"
"$PY" -B "$D/custody.py" formal "$S/formal01"
```

[合成测试](test_custody.py) 57 项通过，包括重复调用少一次、换序、替换另一侧、路径别名、正文变化、计量异常、缺阶段记录、未运行、错误导入、C 分析使用交接副本与后继 H 索引、缺轨迹和权限缺证。
