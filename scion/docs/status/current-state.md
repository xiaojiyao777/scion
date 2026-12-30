# Scion 当前状态

2026-12-30 北京时间 · `codex/v0.5-dev` · [任务](../../TASK.md) · [阶段复盘](../planning/v0.5/v05-research-review-and-p6-next-20261213.md) · [设计索引](../../design/v0.5/README.md)

## 当前验收

v0.4 机制阶段已收官，`v0.4` 指向 `eb339d32`，经 `6befa390` 合入 `master`。[原科学目标部分达成](../planning/v0.4/v04-stage-review-and-v05-research-mechanism-proposal-20261114.md)。v0.5 处于实证验证期。P0–P7 均有设计及相应实现或评测工具。当前没有完成版本终验。

|层次|结论|证据与限度|
|---|---|---|
|E1 工程|P0–P4、P5c 已实现并有离线验证|O/M 默认关闭。两问题已有 runner、checker、隔离、计量、角色权限、清理前保留、fresh import、调查主动结束及对应测试。[模块与源码](../planning/v0.5/v05-research-review-and-p6-next-20261213.md#逐模块核对)|
|E2 能力|[12 月 3 日八槽](../experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md)满足原合同|Warehouse 有实测后修正解释并改变行动的同链双评。三条条件复用含两条导入、一条自然后续 H。无正式 H/C 导出。早期失败、分歧和无收益保留在[实验索引](../experiments/v0.5/README.md)|
|E3 机制效果|前两批中断。[第三批分段复盘](../experiments/v0.5/v05-p6-formal-renewal-postrun-20261226.md)已完成 300 槽独立双评，B−A +7、C−B +1 个百分点，两项原生最终分类均为 `incomplete`|共同支持 213 槽，51 槽争议。两评都识别全部处理臂。原中断及账户供给变化保留，无一项证实预定增益|
|E4 独立算法收益|[第三批全量交接与曝光核对](../../experiments/v0.5/p7_renewal_audit/postrun.md)完成，四个预留提名的独立性均为 `unverified`，零次确认|109 个其他提名无确认额度，5、6 槽无候选。第二批 749 项归档引用均已核回，首批 268 个原候选侧路径仍缺证。CVRP 原 B0 目标仍待证|

## 当前准备与待证事项

[P6 实际输入和后续订单时点](../experiments/v0.5/v05-p6-followup-offline-20261230.md)已完成[设计](../../design/v0.5/v0.5-p6-followup.md)、实现与两题六条离线演练。04 更正后的输入未再跑，找回的第二稿观测仅属主单。独立开关允许自选比对两份可见输入，或在首位 C 首次可提交的普通请求中给出预定后续单。四份指定单均在第 9 轮出现，两条反向脚本先修正解释再换稿复测。六次微型首筛均未过质量。仅验证工程路径，无新增模型样本。下一步验证新订单及两读材料能否区分原预测、预案和实测后的改变。

[P6 六槽订单双评](../experiments/v0.5/v05-p6-scope-postrun-20261230.md)已封卷。六行全部完成，172 次研究生成加一次探针。五次首筛、一次有据结案。H→C 采纳并实测 3/6，有 C 时 3/5，均为限定开发命题。两槽开放未查得推翻本人预测的完整轨迹，四槽指定仅 03 在可交时测到指定单，方向符合预期。两组反证响应率均不可估。04 交接的是旧错单，保留争议。未启动 252 槽或 P7。

[P6 同稿后续订单离线验收](../experiments/v0.5/v05-p6-boundary-offline-20261229.md)完成。两题共八条脚本路径，四条支持后交首稿，四条反向后先改判、再换稿复测。64 次公开求解及独立检查、12 次开发测试。八次测试用首筛均未过质量。旧八槽 H 写笔记 6、主动交接 5、C 完整实收 3，语义承接另核。后续按此[区分主动发现与指定条件下的反应](../../design/v0.5/v0.5-p6-boundary.md)，不从脚本推断自主性。离线脚本未使用真实模型。

[P6 八槽公开诊断与双评](../experiments/v0.5/v05-p6-choice-factorial-postrun-20261229.md)已完成，8/8 首筛，研究 216 次加一次探针。5 槽获准即交，3 槽再测后交。39 次可附言均未写，配对 1 次，另 7 槽复用 H 条件。双评严格改判 0/8，主单均符合预期，没出现仍可交时本人实收的有效反证。两次开发否决均在窗口前。首筛通过 3、待扩大 1、未通过 4，无晋升。[两次配送校准失败与初次演练停批](../experiments/v0.5/v05-p6-choice-factorial-launch-20261229.md)保留。后续订单的离线校准见上。

[P6 即时提交复盘与离线验收](../experiments/v0.5/v05-p6-research-choice-offline-20261229.md)已区分开发资格、实测取舍、严格改判和正式成效。48 次双通过实收中 47 次当轮提交，即使计数仍允许改稿再测也有 41/42。23 个共同主引中 22 个已在首次 H 出现。新增私有附言和公开配对均默认关闭。四例脚本均提交，两例先换稿。另有一次仓配脚本稿通过开发检查并导出后，被 V8 同种子复验拒绝，后续通过未消除稳定性疑问。后续八槽独立诊断见上。

[P6 研究判断延续公开 pilot 与双评](../experiments/v0.5/v05-p6-decision-pilot-postrun-20261228.md)已完成。24 槽全部结算，828 次研究调用另加一次探针。05、06 耗尽单槽调用额度。最早判断共同支持 23/24，严格实测改判链 0/24。8 次可读旧会话的后续 H 中，3 次读正文，2 次影响实现。双方均猜中全部处理臂。按原主分规划上界为 252 槽，未启动正式批，E3、E4 不变。

[P6 持续判断、H→C 实测和自主发表](../experiments/v0.5/v05-p6-research-continuity-offline-20261227.md)完成离线验证。两题三臂均以脚本回答通过真实隔离首筛和下一 H 检查。旧批 13 组交接均无 C 读全任一件的记录。02、08 可核同预算，02 实测和送筛稿不同。旧案没有新增公开判断或可估的接收效应。[24 行离线分配](../../experiments/v0.5/p6_decision_offline/README.md)为该次离线准备，与上述真实派发分列。E3、E4 不变。

[P6 新订单自主反证双评](../experiments/v0.5/v05-p6-falsification-postrun-20261227.md)已封存。gpt-6.2-sol / high，八位作者，372 次研究生成加一次探针。六份首筛、两次结案，八次均有据。03 在提示侧自选变体区分两说，G 1/8，本人预期被推翻、改判及严格同链 Q/R/L 均 0/8。07 修正测试，06 正式延续旧 H 依据。一次 C 自然放弃未发表，八个后继因无资格留空，接收效应不可估。原始 16 位表仍 incomplete，条件排程已完成。[逐槽与复算](../../experiments/v0.5/p6_falsification_review/README.md)仅供只读复核。本批不改变 E3 或 E4。

[P6 三项离线校准](../experiments/v0.5/v05-p6-evidence-calibration-20261227.md)已核回。五卷双评确认三次实现诊断、一次本人预期冲突，无严格改判。南浦和后设望津可分开预测，青堤不稳定。原脚本只实收检查值及状态，整件读取超限，另两次单页读取核到完整解。自然放弃 0/3 发表，接收作用不可估。157 项回归通过。未重判原票，未开新真实研究。

[P6 四前序十二后继及两阶段双评](../experiments/v0.5/v05-p6-inquiry-postrun-20261227.md)于 12 月 27 日完成。gpt-6.2-sol / high，运行版 `9a10516f`，[预注册](../experiments/v0.5/v05-p6-inquiry-launch-20261227.md) `0f7a9092`。15:00:59 结束，研究派发 1,058/1,792，另一次探针。16/16 首次实测交付且有据处置，14 个候选、2 个主动结束。首筛 2 过、1 待扩筛、11 未过，零晋升。保留[逐槽失败与交接](../../experiments/v0.5/p6_inquiry_review/terminal.md)，不续跑。

[共同见证](../../experiments/v0.5/p6_inquiry_review/witnesses.md)中，12 个后继均实收前序，先解释再行动 6/12（另 1 未决），正式 H 依据延续并交付相应假设 7/12（另 2 未决）。匹配组同一 C 同限额配对 1/4，普通组 0/4。没有前序 C 放弃，传播条件率不可估。引导与普通组自建区分实验均 0/4。装载 06、08、16 在首稿无改善后分析工作量、改稿并重测。明确反证 1/16，严格改判 0/16（另 1 未决），外部继承到自主反证改判并改变行动 0/12。两题各一对订单，无法推断稳定增益。

[P6 自选对照、公开判断与反例实验](../experiments/v0.5/v05-p6-controlled-inquiry-offline-20261227.md)已按[先行设计](../../design/v0.5/v0.5-p6-controlled-inquiry.md)完成离线联测。三项独立配置默认关闭。两题直接交接及一次真实候选选择共九次公开求解，C 都实收同预算原版和草稿检查，均持平。放弃后，新 H 自取公开判断与依据，审计理由保持私有。[另八个脚本会话](../../experiments/v0.5/p6_counterevidence/README.md)覆盖反例、印证和换序，共 20 次完整实收。脚本预设了分支，未证明模型自主改判、研究库增益或独立算法收益。这些脚本不计入上面的真实研究，E3、E4 状态不变。

[四个自然前序与八个新条件后继](../experiments/v0.5/v05-p6-transfer-pilot-postrun-20261227.md)于 12 月 27 日 01:52:43 完成。12/12 槽，518 次研究请求、另一次探针，10 槽送筛、2 槽有据结束。独立双评共同支持首次交付 11/12、有据处置 12/12、跨条件选择 8/8。4 个有库后继都实收旧件，装载 06 在说明适用差异后行动，06、11 在正式 H 明确继承。唯一自然后续 H 在 04。严格同人反证改判及自主新区分实验均 0/12。7 个 C 有有效草稿实测，0 个在收到草稿检查后再改稿。[公开换序复测](../../experiments/v0.5/p6_transfer_review/replay.md) 44 胜 24 平 0 负，有库与空白后继各 20 胜 12 平。正式首筛 1 过、3 待扩筛、6 未过、零晋升。复测只支持已曝光条件的算法表现，未证明外部库增益。[原件与票据复算](../../experiments/v0.5/p6_transfer_review/README.md)

[P7 逐项核对](../../experiments/v0.5/p7_research_custody/README.md)只能核当前可见的原件、路径和投影。正式原件同账户可写，逐次套件挂载及独立角色访问记录仍缺。I9e 为 `unverified`。本次 P6 诊断不提名、不抽取确认数据。E3、E4 沿用上表。

## 12 月 26 日的 P6 真实诊断与 P7 隔离

[两题八槽终态与独立双评](../experiments/v0.5/v05-p6-loop-postrun-20261226.md)已结算。13:38:28 至 15:10:23，532/1,152 次研究派发，另一次探针。8/8 进入一次正式筛选，零未运行。首次完整检查送达 7/8，本单有据送评 8/8。4/4 外库槽读到前序，实质继承 0/4。唯一自然后续 H 收到旧笔记和脚本，未收到只供审计的 C 放弃理由。严格同人改判和自发新对照各 0/8。正式首筛装载 4 过，配送 1 待扩筛、3 未过，零晋升。评测者另做 28 对已曝光公开复测，19 胜 9 平。无新增 E3 或 E4 证据。[复算入口](../../experiments/v0.5/p6_loop_live/README.md)

[P6 交接说明校正](../../design/v0.5/v0.5-p6-handoff-clarity.md)后，按[跨条件设计](../../design/v0.5/v0.5-p6-transfer-decision.md)完成[交接核验与平衡复测](../experiments/v0.5/v05-p6-transfer-checks-offline-20261226.md)。实际 9 次 C 会话均未收齐同次实测的请求、状态和检查，未另写可交给后继的 C 笔记。脚本可走通。56 对已曝光条件下的复测为 34 胜 21 平 1 负，28 个版本条件组合有 3 个换序后胜平负变化。24 个旧解在真实约束变化后失效，重跑均可行。装载无法减车时 3 个版本仍能降本。[16 个构造片段的独立双评](../experiments/v0.5/v05-p6-transfer-calibration-offline-20261226.md)每人 80 项终判和阳性时点均与预设相符。只支持评审方法，未新增自主行为证据或正式样本。

[P7 I8](../../experiments/v0.5/p7_isolation_rehearsal/README.md)发现默认正式和固定执行路径的 8/8 个子进程能读取本格之外的临时标记，未证实真实泄露。[I9 正式隔离](../experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)在两个入口增加 `--isolate-formal`，两题公开小例已核实际求解、正式 pytest、配对入口、失败路由和材料投影。默认路径未切换。未进行真实权限全程核验、独立抽样或确认。历史提名不补测。

## 12 月 26 日的离线验收

- [P6 实测交付](../experiments/v0.5/v05-p6-result-delivery-offline-20261226.md)在原预算复现 3 次 CVRP 截断，开启有界诊断后 3/3 获得可行解，独立核距均 15。Warehouse 64 脚本在七轮内收到两侧 (0, 800)，公开动作 3→5。原 C 决定前两侧均未读。
- [P6 历史继承](../experiments/v0.5/v05-p6-continuity-offline-20261226.md)两题均通过自然关闭和 fresh import 的脚本核对。六处历史正文共 7,881 字节核回。新增导航使六份用户提示合计增加 15,037 字节。[四项开关](../operations/experiment-runbook.zh.md#公开结果与材料延续)均默认关闭。
- [P6 改判验收](../experiments/v0.5/v05-p6-research-loop-offline-20261226.md)区分实测、实收、同人修正、继承和同链行动。已回放第三批五个指定槽与原 E2 开放例。两位评审在四段校准中分别识别一段继承及另一段实测后提出并实跑新对照。没有同链或明确反证改判。这项离线校准未调用研究模型，旧批不重评。
- [P7 新隔离方案](../../design/v0.5/v0.5-p7-prospective-isolation.md)将全历史可证与锁定候选后的前瞻抽样分开。[合成复算与局部权限测试](../experiments/v0.5/v05-p7-prospective-offline-20261226.md)已通过，覆盖公开分析沙箱内临时哨兵的 16 次拒绝。未检验真实评测全程或实际随机来源，无新确认。

## P6 研究与存储

- [第三批分段执行终态](../../experiments/v0.5/p6_segment/terminal.md)于 12 月 21 日 04:32:58 北京时间确认后段结束。前段 165 槽、后段 135 槽无重复或遗漏，保留前段人工中断。10,022 次研究调用、1,143 次正式评价，269 槽达四阶段，31 个诊断槽调用耗尽。113 槽有正式晋升。公开评审树已复原，60 槽的 61 处中间候选捕获缺口保留。[评审原件复核](../../experiments/v0.5/p6_segment/review.md)通过 3,612 处引文。诊断 149/150、开放 64/150 有共同判断。194 条共同判断出现在首个 H 会话。[过程诊断](../../experiments/v0.5/p6_segment/observations.md)记录唯一一次同预算公开基线与草稿对照、CVRP 三次输出截断和六个旧笔记或输出回读。
- [P7 预留审计](../../experiments/v0.5/p7_renewal_audit/README.md)与[全分配复算](../../experiments/v0.5/p7_renewal_audit/postrun.md)确认 113 个提名。原 4、10、11、12 槽与各自完整起点均通过固定入口预检。已核范围内无冲突，首批 15 个 Warehouse 工作区缺失记录涉及 52 份指标及 322 次使用。冻结全局检查覆盖两题，四项均未启动，不补位。
- [四槽 C 证据提示对照与独立双评](../experiments/v0.5/v05-p6-choice-postrun-20261215.md)12 月 14 日 22:50:47 结束，347 次派发，另计 1 次探针。首 C 完整决策见证 0/4，云汀两槽首 C 都在决定前失败，后续均提交且未过筛，青岚两槽由 H 有据结束。一次同版公开实测 718→707，做决定的 C 没读到两侧分数。无共同确认的同人严格改判。独立于正式 E3。另有[脚本与 checker 离线回读](../planning/v0.5/v05-p6-choice-readback-20261215.md)，未改变运行时。
- [C 提交或放弃的离线核验](../experiments/v0.5/v05-p6-code-choice-offline-20261214.md)已完成。原四槽都收到基线描述，均未收到 H 同次观察的完整三件。旧接口只在常规轮用尽后提供明确放弃。新增[证据提示和提前放弃](../operations/experiment-runbook.zh.md#c-的研究选择)两个独立选项，默认关闭。复放 219 份请求，脚本在两题完成原件交接、同预算比较、放弃与后继 H 回读。6 次公开主体和 6 次独立检查均有效。没有新增真实模型调用，尚不能判断对研究决策的效果。
- [新订单的 H/C 对照与独立双评](../experiments/v0.5/v05-p6-handoff-postrun-20261214.md)于 12 月 14 日 21:02:43 北京时间结束。219/576 次研究调用，另计一次探针。有库 H 实质继承 2/2。四槽均实现并正式提交，三槽运行了本单草稿，两槽在决定前读到草稿目标。C 自跑基线 0/4，同 C 实施链和严格修正均 0/4。正式 64 对有效，四槽均未过筛。无后续 attempt 或有据放弃可判。保留[冻结口径](../experiments/v0.5/v05-p6-handoff-preregistration-20261214.md)，不追加运行。
- [同预算核验与分析输入反馈](../experiments/v0.5/v05-p6-delivery-offline-20261214.md)完成。72 次公开求解与独立检查均通过。松岚满载 12 对净缩短至 583，但 0.25 秒只满足内部求解，实测版路线日志的导入未通过 C 草稿预检。无该日志的副本仅通过预检。Elara 主测当前单两胜两平，草稿可准备。两题旧单全平。实现来自评测者，不计自主提交或正式收益。B 八次超限的安全反馈及 22 次输入放行均已离线复核，原批结果不变。
- [A 本次订单指向及双评](../experiments/v0.5/v05-p6-focus-a-postrun-20261214.md)于 12 月 14 日 00:21:45 北京时间结案。8/8 主动结束，研究调用 363/768，原题 1/4 误用、明确地址 0/4，净改善一对。唯一变化在松岚满载，原题侧也有一次 502 后更换 H。结案针对本例 7/8，初评支持 6/8、未知 1/8、不支持 1/8。保留跨会话的分段复核。
- [B 自主研究及双评](../experiments/v0.5/v05-p6-focus-b-postrun-20261214.md)于 12 月 14 日 00:39:08 北京时间结案。4/4 主动结束，研究调用 190/384。有库实质继承 2/2，严格继承链 0/2，当前 H 严格链 0/4，本次存在性判据未达到。两题无库也都给出有据建议。松岚有库侧的八次分析拒绝可由编码后输入超限复现。两批均用 gpt-6.2-sol/high，各另计一次探针，零正式阶段，不作为原 E3 或 P7 的完成证据。
- [本次订单与解释修正离线核对](../experiments/v0.5/v05-p6-focus-offline-20261213.md)完成 68 次公开求解及独立检查。四对脚本会话可单独改变题面指向，四次追加观察、四次印证后结束。复查上轮 272 条请求，六份本人笔记中五份回读，仅一份在送达后又有观察。松岚减少润色后多跑但交付距离持平。Elara 两条路径在只复位解池后仍如期改善，只复位随机流时均未改善。未启用新模型会话，题面能否减少误用、自主改判能否出现仍待证。
- [持续研究与索引呈现六槽及双评](../experiments/v0.5/v05-p6-pursuit-postrun-20261213.md)于 12 月 13 日 15:33:56 [全部主动结束](/home/clawd/research/scion-experiments/v05-p6-pursuit-sol62-20261213/operator/execution/batch-terminal.json)。gpt-6.2-sol/high 研究派发 272/576 次，另计一次探针。30 次完整求解与检查，零正式阶段。主判断获支持 4/6。两种呈现下各 2/2 实际使用前序，松岚两次结案均用旧订单作决定。当前严格修正链 0/6，继承链 0/4。固定轨迹两题提示字节减少 32.24%、29.54%，全槽输入 token 分别减少 28.57%、3.62%。各条件仅一次，未证质量增益。
- [持续问题和材料呈现离线验收](../experiments/v0.5/v05-p6-inquiry-offline-20261213.md)覆盖 56 次公开求解及独立检查、582 次旧请求回放和两题的脚本交接。松岚满载例在原时限下 599→583，原例持平。Elara 有一条在第 30 轮停滞的路径放宽阈值后第 133 轮改善，实际工作量增加。均为已曝光案例上的评测侧对照。H 笔记证据链接、源码行分组已接入，独立可选且默认关闭。此处证据限于离线。
- [首批](../planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#正式-p6-停批与后续证据)于 12 月 7 日因共享鉴权停止，120/300 启动，4,540 次派发、436 个正式阶段，33 项 Warehouse 晋升。[终态](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/execution/batch-terminal.json)
- [独立新批预注册](../experiments/v0.5/v05-p6-formal-replication-preregistration-20261208.md)使用 `gpt-6.2-sol/high`。12 月 10 日 09:48:47 触及 `formal_storage_floor`。[终态](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/batch-terminal.json)及[全部处置](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/results.json)记录 222/300 启动、9,492 次派发、753 个正式阶段。75 槽实际晋升，含 3 槽晋升后触及调用上限。末 27 槽出现 3,007 次代理无可用账户 401，新增正式阶段为零。该信号无法逐次区分额度、冷却或账户状态。
- [双评](../experiments/v0.5/v05-p6-replication-postrun-20261212.md#双评与主终点)核对 3,000 处引文。共同支持 135、共同不支持 46、分歧 41、未运行 78。A/B/C 各分配 100，支持数 40/49/46。两评均辨认全部已启动槽的分组。B−A +9、C−B −3 个百分点仅作描述。诊断层各臂均 32，分歧全部在开放题。
- [材料诊断](../experiments/v0.5/v05-p6-material-reuse-diagnostic-20261213.md)复核 C 臂 77 次后续 H。24 次有先前笔记或观察可见，5 次收到这些正文。46 个得分主张均先于第二次 H 或来自单 H 槽，第 139 槽另有后续实测被引用。
- [四对八槽迁移诊断及独立双评](../experiments/v0.5/v05-p6-transfer-postrun-20261213.md)于 12 月 13 日 11:36:43 [全部主动结束](/home/clawd/research/scion-experiments/v05-p6-transfer-sol62-20261213/operator/execution/batch-terminal.json)。239 次派发，零正式段。八个新结论获共同支持，四个导入槽均收到旧笔记。白沙有依据地弃用旧比较并主动停止，Linden 沿用解释并追加核查，满足本批跨条件迁移存在性判据。另两槽分歧，严格实测修正后新增行动 0/8。两侧质量均 4/4，未证增益。研究者编写的前序和短调查不能替代原 E3。
- [自然前序连续调查及双评](../experiments/v0.5/v05-p6-continuation-postrun-20261213.md)于 12 月 13 日 12:33:43 [六槽主动结束](/home/clawd/research/scion-experiments/v05-p6-continuation-sol62-20261213/operator/execution/batch-terminal.json)。343 次派发，零正式阶段。两题均实际交付、回读和分析旧材料，六个限定结论均获共同支持。松岚有沿用与误用分歧，Elara 两评同意排除旧结果但定位到不同行动。同一行动共同见证 0/2，后续严格修正链 0/4，跨会话修正链 0/2。空白后续也都答对，两评均识别全部组别。已查输入无已知面板冲突，不改变正式 E3 或 P7。
- [故障修复与回归](../experiments/v0.5/v05-p6-replication-postrun-20261212.md#离线复现与验收)在 `c677f72d` 后防止重复发布公开输入。显式停批选项配合零重试可在首次明确代理不可用时停止。旧批数据不重写。
- [12 月 13 日冷存与复原](../experiments/v0.5/v05-p6-replication-postrun-20261212.md#故障原件冷存与恢复)已释放 9.94 GiB。8,746 条在线轨迹和归档 746 条合计 9,492 条。全量原路径采集前必须恢复。存储和进程状态均需现场重查。

## 仍需保护的边界

通用层不解释具体算法机制。`OperatorConfig`、`ChampionState.operator_pool` 和旧配置仍有算子形态债务，避免扩展。早于 P4 的部分完整树缺失，无法用当前保留逻辑补证。实际权限、停止和科学判定见 [V3](../../design/scion-architecture-v3.md)。历史工程回归及完整交接可在仓库执行 `git show d41e12b8:scion/docs/status/current-state.md` 和 `git show d41e12b8:scion/TASK.md` 查阅。

## Scientific checkpoint

[Warehouse 合成研究](../experiments/v0.4/v0.4-warehouse-v3-continuity-synthetic-36stage-r8-postrun-20260808.md)与[独立复验](../experiments/v0.4/v0.4-warehouse-v3-continuity-r8-heldout-replay-postrun-20260809.md)支持 v1→v2→v3。[生产风格迁移](../experiments/v0.4/v0.4-warehouse-v3-production-transfer-prod12-24stage-r1-postrun-20260809.md)与[独立复验](../experiments/v0.4/v0.4-warehouse-prod12-independent-heldout-v1-postrun-20260809.md)支持 v1→v2。这些是历史结果。

CVRP 原始 B0 的独立保留收益尚未确认。必须区分比较器。

- [R3i](../experiments/v0.4/v04-cvrp-r3i-long-run-adaptive-history-postrun-20260904.md)取得正式晋升，[R4 原 B0 独立检查](../experiments/v0.4/v04-cvrp-r4-r3i-v2-retained-b0-confirmation-postrun-20260905.md)没有确认保留优势。
- [R20](../experiments/v0.4/v04-cvrp-r20-r19-final-b0-fixed-postrun-20261009.md)对含构造器工程修复的 B0-fixed 通过筛选，验证不确定。原 B0 单列。
- [R22 C3](../experiments/v0.4/v04-cvrp-r22-retained-path-autonomous-postrun-20261018.md)和 [R23 局部确认](../experiments/v0.4/v04-cvrp-r23-r22-final-local-fixed-postrun-20261024.md)有个别正向信号，整个人口效果不利或不确定。
- [R24](../experiments/v0.4/v04-cvrp-r24-stable-advantage-autonomous-postrun-20261026.md)、[R25](../experiments/v0.4/v04-cvrp-r25-counterfactual-evidence-autonomous-postrun-20261028.md)、[R26](../experiments/v0.4/v04-cvrp-r26-scope-and-net-benefit-autonomous-postrun-20261114.md)均对照完整 R22 C3。R24 A2 通过扩展筛选，未通过验证。R25 和 R26 所有阶段聚合效应均为零。

C3 记录位置为 `/home/clawd/research/scion-experiments/v04-cvrp-r23-r22-final-local-fixed-20261018/input_snapshots/candidate`。用作新起点不继承晋升或保留收益。筛选存在自适应选择，扩样重跑初始单元，普通自主运行以 champion 优先。不能合并这些重复行，也不能用新 seed 推断实例未曝光。后段私有结果不进入 H/C。
