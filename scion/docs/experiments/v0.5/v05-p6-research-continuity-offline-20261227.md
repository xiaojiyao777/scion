# P6 研究判断延续与正式对照的离线验收

2026-12-27 北京时间 · [编码前设计](../../../design/v0.5/v0.5-p6-research-continuity.md) `565132c3` · 运行时 `c779cd88` · [三臂演练和补充评审](../../../experiments/v0.5/p6_decision_offline/README.md) · [复算原件](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227)

**两题的研究判断可以跨请求、H→C 及关闭后的 attempt 延续。尚未证明真实 agent 因此改变研究选择。** 本轮验证自选读写、真正交付和证据归属。没有新真实生成、外部确认、历史补跑或重投票。原 E3 仍为 incomplete，E4 未验收。

## 为什么从原主终点之外再看一次决策

[第三批 300 槽](v05-p6-formal-renewal-postrun-20261226.md)的 213 条共同支持里，194 条在首个 H 会话就已表达。后续 H 有 82 槽能看到旧条目，6 槽实收旧笔记或输出。其中 4 槽的合格判断更早就出现，另 2 槽双评有分歧。117、174 具备研究延续的具体迹象，却已没有提高二元主分的空间。B−A 和 C−B 仍分别是 +7 和 +1 个百分点，均未证实 +20 个百分点的目标。不能用后来的行为替换原主终点，也不能从主分直接推断延续无用。

[最近八位作者](v05-p6-falsification-postrun-20261227.md)进一步分开了三个问题。

1. 03 自选有区分力的变体，测前对两种解释都开放。07 改变测试条件，尚无证据说明旧稿在原条件下触发了被怀疑的内部事件。两例都值得保留，但缺少本人事前方向判断遇到反证后转向的全链。原 G 1/8，Q、R、L 均为 0/8。
2. C 有机会据 H 预测做对照。获批文字可以传递主张，授权交接可以传递可查原件，预算匹配可以传递条件。三者都不能证明 C 在作决定前亲自核对了原件。若 H 预测、C 反驳，归入跨角色研究，不改写为同一个人的改判。
3. 06 的后继 H 实际沿用了前一 H 的枚举，但 C 对接口的放弃理由停留在私有审计区。缺少可传判断时，无法估计新订单接收者的反应。自动提取私有理由会改变研究者的选择权，也会把作者从未发表的主张带给后继。

## 已验证的机制

### C01、J1–J6 本人判断

`note_readback` 需要 O。H/C 自选 `write_research(kind=note, read_note=true)`，写成后再付一次公开动作读本人原件首页。上限取 4096 与 max_read_bytes 的较小值。完整页包含原始文本，长页保留原字节与偏移，后续可按原接口续读。修改判断另写新件，`supersedes_ref` 不抹掉旧件。笔记文本只出现在用户数据区。不追加模型轮次、不强制预测，也不省去后续请求的上下文成本。

[运行测试](../../../scion/tests/test_note_readback.py)和[取证反例](../../../scion/tests/test_judgment_evidence.py)覆盖两题实测、稿号、读写和分页边界、失败后留存、预算、中断、未派发和失败请求。新开关关闭时，[40 种配置、400 份请求](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/note/legacy.log)与设计提交的旧回读路径一致。这一对照不包括另行修改的放弃说明。

旧批 9 篇 H 笔记均在后续请求读到，6 次单读、3 次合读。按[原文逐篇回放](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/note/cost.log)全部可完整读回，共 10,288 字节。按同一独立页比较，原有 Base64 保留，增加可读原文与来源使 9 页合计多 19,695 个字符，单页多 1,213–3,509 个字符。没有将字符折算为 token、完整请求或真实生成成本。应关注说明是否来得更早、是否影响行动以及占用后续上下文的代价。

### C02–C04、CR1–CR5 跨角色证据

`handoff_readback` 需要 O 和 `matched_observations`。H 选择本次完整组，C 普通轮可用新地址选择 `read_research(handoff_observation=…)`，一次读齐公开状态、展开请求和独立检查。只访问 C 获准副本与合法输入。总量超限、混参、缺件或来源不符时不交付部分页。读取不运行求解器，匹配实测仍由 C 另选。[接口反例](../../../scion/tests/test_handoff_readback.py)含旧地址、分支、同长变造、非交接组与超额。

[离线读者](../../../tools/p6_judgment_evidence.py)核成功请求、真实用户数据、来源、当轮权限、动作余量与实际字节。对整组先核完三页再记首次实收。[跨角色核查](../../../tools/p6_cross_role.py)比对获批投影、实测版本、输入、种子、求解参数、源码配置、执行环境、申请与生效限额、判断和后续动作时序。工具只能复核物证。冲突的含义、受测量是否对应解释、改行动是否因这条证据而起，仍须独立双评。

[旧批 16 个位置回放](../../../experiments/v0.5/p6_cross_role_offline/README.md)核 372 次派发，7 个 C 会话，13 组选入交接，C 完整读回任一件的组数为 0。装载 02、08 有等额对照，02 测 v1 送 v2，04、06 实际限额改变。原批[终态核查](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/recheck.json)及[原双评报告](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/report.json)与封存结果逐字节一致。

### C05、F01–F04 放弃经验

[两题各五种选择及原可见、隐藏对照](../../../experiments/v0.5/p6_publication_offline/README.md)分别核普通笔记、只写私有理由、自愿一句 why、新增信息引用普通笔记及重复原文拒配。只改说明，维持原权限和收费。后继按新地址取得材料后还须先说明适用性，再观察实际行动。两侧均能读到的事实不能归功于新增项。旧四臂脚本能证明交付与时序，不能证明行动改善。

本批只有 1 次提供同轮发表选择的真实自然放弃，0 份可独立投递。另三次旧案不混入这个分母。八个接收位置均因条件未满足而没有运行，保留原始缺位和不可估结论。

## C06、C07 正式目标与资源

[离线表](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/matrix-final.json)采用已曝光的六题候选池和原三个种子。两类问题各分诊断、开放，两次有放回抽样。配送诊断两次均抽到 01，装载诊断抽到 02、01。两道开放题分别重复。8 个配组三臂共 24 行。各臂均 formal_target、四个正式阶段、无外部导入。A 关闭 O/M。B 和 C 同开 O、匹配、检查回读、本人笔记和交接组读，仅 C 另开 M。调查提示、提前放弃、同轮发表与主动结案均不进入正式对比。

[CLI 演练](../../../experiments/v0.5/p6_decision_offline/test_formal_rehearsal.py)用独立小样本，脚本只替代模型回答。首版两题均用共享输入，第二版装载另由脚本读回原输入，H 用相同内容新建输入，C 收到改名副本。每版六槽都实际经过 Contract、Verification、隔离首筛、继续探索和下一 H，首筛每槽一对。首次反例失败仍 veto，改稿再测后 ready 立即导出。三臂都可读正式历史，B 看不到旧判断，C 臂可读已关闭 H 和 C 的公开笔记。检查完下一 H 后主动注入故障，各槽按预期报 PROVIDER_CALL_BLOCKED_INFRA、退出 20。没有宣称跑满四轮。

[第二版轨迹](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/cli-role-final.log)中配送 A/B/C 有 11/20/21 个模拟请求，装载 10/21/22。B/C 均实跑 current、base、draft。配送第 8 轮、装载第 10 轮的 C 请求实收三件，早于第 13、14 轮的草稿实测。两题均为 v1 实测、v2 导出。脚本特意保留这一差别，不能把 v1 的实测结果转给 v2。

|额度|诊断单槽|开放单槽|24 槽合计上限|
|---|---:|---:|---:|
|生成调用|48|192|2,880|
|外层秒|1,800|7,200|108,000|
|正式阶段|4|4|96|
|B/C 公开求解、分析、独立检查各自启动|24|96|各 960|
|B/C 公开墙钟、CPU 秒|300 / 180|1,800 / 1,200|16,800 / 11,040|
|B/C 公开材料写入限额|512 MiB|2 GiB|20 GiB|

20 GiB 是各槽配置上限相加。实盘峰值还取决于同时展开的文件、留存件压缩、索引和评审副本。不能据此推断必须空出 20 GiB，也不能用脚本小样本外推容量。没有为本轮预占磁盘。

[规划检验](../../../experiments/v0.5/p6_decision_offline/test_matrix.py)调用原统计工具，缺乏语义核对和原件的合成摘要一律未知。单独算例中，若两项比较各层不一致均为 0 或均为 2，目标半宽下最小 m 分别为 19、35，即 228、420 槽。未知按最坏情形参与规划。两个端点均非本轮样本量决定。旧批 300 槽、旧票和演练结果都不充当新 pilot。

## 缺陷、验证和后续

[最初四个漏检](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/note/edge.log)包括改写来源、输入超额、额外页字段和错误 schema 分支，[修复后全部拒绝](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/note/repaired.log)。独立审查还复现了借用 H 笔记当 C 解释、稿号不变但补丁消失、共享输入伪装成历史和动作余量不足。已补负例。前两种在两题上的四次误过以及发表脚本的早期失败均见对应分项记录。

[运行与权限回归](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/regression-01.log) 500 项、[交接及发表取证](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/evidence-final.log) 228 项、[统计和原评审回归](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/matrix-test.log) 82 项及[矩阵与 CLI](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/cli02.log) 4 项全部通过。发表 14 项和矩阵 2 项重复，按[合并收集清单](/home/clawd/research/scion-experiments/v05-p6-decision-offline-20261227/collected.log)去重后为 798 项。新增 Python 文件通过 Ruff 检查和格式核对。原 controller.py 与 session.py 的 8 项历史静态检查告警在设计提交上可复现，本轮未作无关清理。

**下一项为这套正式条件下的真实公开 pilot。** 先锁定实际题池曝光、运行树、两题 Protocol 可达性、研究与正式输入隔离、模型和额度、逐槽参数、停止和留存方案，实测单组展开及冷存余量。明确故障、供给等待和总截止，禁止用补跑挽救原表。用独立双评和原规则估算 m 与成本。在正式样本前排除所有已曝光题族。原四层主终点和预定方向不变。按[补充评审表](../../../experiments/v0.5/p6_decision_offline/README.md#尚须为真实-pilot-明确的共同指标)另记首次判断以后的实际决策，不以某一臂独有的工具作为三臂共同成功条件。P7 另做独立隔离，未消耗任何确认额度。
