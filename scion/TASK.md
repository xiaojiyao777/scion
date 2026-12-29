# Scion v0.5 当前任务

2026-12-29 北京时间 · [当前证据](docs/status/current-state.md) · [机制复盘和验证设计](docs/planning/v0.5/v05-research-review-and-p6-next-20261213.md) · [分层验收](design/v0.5/v0.5-research-mechanism-acceptance.md)

**让 agent 围绕一个持续的算法问题，自主观察、实验、修正解释，再提交正式 H/C。** 有证据的无候选结论同样保留。长期目标是完整算法在独立问题人口上保有相对于明确基线的改进。CVRP 原 B0 目标仍待证。

## 当前执行与下一项核验

**[P6 24 槽公开 pilot 已完成并封卷](docs/experiments/v0.5/v05-p6-decision-pilot-postrun-20261228.md)。** 22 槽正常完成，05、06 触及单槽调用上限。最早判断共同支持 23/24，严格改判链 0/24。[主终点区分力、实测机会与识臂风险](docs/experiments/v0.5/v05-p6-research-choice-offline-20261229.md)已复核。每层 21 组、252 槽只作保守规划上界，未启动正式批。不重派研究或双评。

## 下一项可证伪工作

[P6 研究选择机制](design/v0.5/v0.5-p6-research-choice.md)与[决策评价](design/v0.5/v0.5-p6-research-decision-assessment.md)仅完成离线验证。在未曝光任务上先验证两种结果可辨、两种行动均合法、盲评不会从工具名称直接获知处理臂。先固定 O/M、角色可见范围和资源，分别验证附言是否仅增加表达、配对是否仅减少调用，再判断是否改善自主研究。保留原主表和严格改判，不将延迟 ready 当成进步。任何新真实研究须另行确定终点、样本、预算、停止和评审，当前不执行。

## 既往研究与待证事项

[新订单自主反证双评](docs/experiments/v0.5/v05-p6-falsification-postrun-20261227.md)已完成。8/8 有据处置，1/8 自主区分，0/8 本人预期冲突，0/8 严格改判链。一次自然放弃未发表，四对后继按资格未运行，复用效应不可估。[只读复核](experiments/v0.5/p6_falsification_review/README.md)保留全部票、原始失败与缺位。本批不补位、不续跑。

[三项离线校准](docs/experiments/v0.5/v05-p6-evidence-calibration-20261227.md)已完成。双评确认 06、08、16 是实测后的实现诊断，未确认严格改判。南浦和另出的望津可区分两说，保留青堤不稳定、整件读取超限和前期失败。自然放弃 0/3 留下可传判断，接收作用不可估。[原分项对照](docs/experiments/v0.5/v05-p6-inquiry-postrun-20261227.md)严格继承链仍 0/12，原票与争议不变，不续跑。

[研究判断延续与正式对照](docs/experiments/v0.5/v05-p6-research-continuity-offline-20261227.md)已完成[设计](design/v0.5/v0.5-p6-research-continuity.md)、实现和离线验证。两题六槽用脚本回答走完真实隔离首筛与下一 H。本人选择笔记回读，C 可自取获准的整组实测，放弃理由仍由作者自愿发表。旧批 13 组交接均无 C 读全任一件的记录。保留旧结论，未开真实队列。

[第三批分段双评和原生分析](docs/experiments/v0.5/v05-p6-formal-renewal-postrun-20261226.md)已封存。A、B、C 各 100 槽，分别 66、73、74 槽获得共同支持。仅凭最早判断无法识别后续研究的改进，213 条中 194 条已在首个 H 会话表达。原人工中断继续使 E3 两项 `incomplete`。不要重新派发本批。

本轮已按设计完成[实测交付](docs/experiments/v0.5/v05-p6-result-delivery-offline-20261226.md)、[历史材料延续](docs/experiments/v0.5/v05-p6-continuity-offline-20261226.md)、[同人改判验收](docs/experiments/v0.5/v05-p6-research-loop-offline-20261226.md)和[P7 离线检查](docs/experiments/v0.5/v05-p7-prospective-offline-20261226.md)。三个 CVRP 截断均可在原限额以内避免。64 号脚本在原七轮内实收两侧相同目标，实际多用两个公开动作。两题后续 H 能复核旧件。四个新选项默认关闭。

[两题八槽与两阶段双评](docs/experiments/v0.5/v05-p6-loop-postrun-20261226.md)已经完成。[终态复算](experiments/v0.5/p6_loop_live/README.md)含全部八个送筛版本、失败与事后公开复测。最初检查交付 7/8，本单有据送评 8/8。严格改判 0/8，外部前序实质继承 0/4。06 有自然后继 H，但前一个 C 对接口限制的判断只留在审计区。不要重派本批。

1. [四前序八后继终态与两阶段独立双评](docs/experiments/v0.5/v05-p6-transfer-pilot-postrun-20261227.md)已完成，禁止续跑。12/12 有据处置，8/8 后继能按条件选择。外部旧研究 4/4 实收，先说明再行动 1/4，正式 H 同步继承 2/4，严格同人改判和自发新对照均 0/12。相对原树的[公开换序复测](experiments/v0.5/p6_transfer_review/replay.md)有库、空白各 20 胜 12 平。[新机制设计](design/v0.5/v0.5-p6-controlled-inquiry.md)和[离线验收](docs/experiments/v0.5/v05-p6-controlled-inquiry-offline-20261227.md)已验证两题严格配对、放弃时公开判断、后继 H 取证和正反条件。[新单分项研究](docs/experiments/v0.5/v05-p6-inquiry-launch-20261227.md)已按冻结方案完成。禁止补跑、续跑或重复探针。正式 E3 仍待证。
2. [P7 I9 正式隔离](docs/experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)与[研究侧保管核对](experiments/v0.5/p7_research_custody/README.md)已实际复核。两个入口须显式 `--isolate-formal`，默认路径仍有 [I8 缺口](experiments/v0.5/p7_isolation_rehearsal/README.md)。此前演练 76 份、本批诊断 544 份正式输入原件仍由同一账户持有且可写。下一项验证独立保管账户、逐次正式套件与输入挂载和全时段访问记录。此诊断没有 P7 提名和确认额度。按[前瞻设计](design/v0.5/v0.5-p7-prospective-isolation.md)另行锁定确认研究后才可获得外部随机输入。I9e、E4 尚未完成。
3. [旧 P7 全分配复核](experiments/v0.5/p7_renewal_audit/postrun.md)的 4、10、11、12 保持未运行，5、6 不补位。268 条原始来源缺口只能按旧合同用当时原件或可关联副本补证。不能为旧批换面板。

## 已封存的机制诊断

[给定前序四对八槽](docs/experiments/v0.5/v05-p6-transfer-postrun-20261213.md)和[自然前序六槽](docs/experiments/v0.5/v05-p6-continuation-postrun-20261213.md)均已独立结算。后一批两题都交付和实际分析了前序，空白侧也独立答对。两条迁移有不同类型的行动分歧，后续严格修正链 0/4，跨会话修正链 0/2。此前的六槽和八槽均不续跑。

[两项离线核对](docs/experiments/v0.5/v05-p6-inquiry-offline-20261213.md)已完成。评测者在已曝光条件下验证了可继续追问的算法现象。原请求回放证明索引可以无损缩短，原生交接验证了闭库后可沿笔记引用找到原始输入与实测。两个开关默认关闭。

[持续研究与索引呈现六槽及独立双评](docs/experiments/v0.5/v05-p6-pursuit-postrun-20261213.md)已结算。4/4 有库槽有共同确认的复用行动，两个松岚有库槽又用旧订单作了本次决定。当前严格修正链 0/6，继承链 0/4。固定各分组槽轨迹，用户提示字节分别减少 32.24%、29.54%。不能据此推算研究质量。保留[原件与复核入口](experiments/v0.5/p6_pursuit/README.md)，不追加运行。

本次[订单指向与修正机会的离线验收](docs/experiments/v0.5/v05-p6-focus-offline-20261213.md)已完成。八个脚本会话验证了题面传递、按输入实测、修订和继续或停止，两题合计 68 次完整求解与独立检查。复查上轮 6 份本人笔记，5 份回读，只有 1 份送达后又有观察。脚本分支和评测侧反事实不能作为自主改判证据。

[A 订单指向对照](docs/experiments/v0.5/v05-p6-focus-a-postrun-20261214.md)和 [B 自主研究对照](docs/experiments/v0.5/v05-p6-focus-b-postrun-20261214.md)已独立双评并封存。12 槽全部主动结案，无正式提交或晋升。两批均不续跑。A 只有松岚满载一对改善，原题槽也经历了生成失败和更换 H。B 两个有库槽都承接了前序，四个当前 H 都没有可核验的严格改判链，两个空白槽也独立给出了有据建议。

[同预算算法核验和工程验收](docs/experiments/v0.5/v05-p6-delivery-offline-20261214.md)完成。评测者的两项实现都在部分已曝光订单上改善了完整求解。松岚的实测版路线日志不符合草稿导入限制，去掉该项的副本仅通过预检。Elara 改善了两个种子的质量，另外两个达到下界反而更晚。新单一订单工具与联合分析的两层大小反馈已通过原件核对。B 的八次真实拒绝及严格链判断保留。

> 前序研究能否帮助 agent 自主提出和实现改法，在陌生公开订单的原预算下取得净改善，或者更早发现不适用的条件？

1. [两题新单对照与两阶段双评](docs/experiments/v0.5/v05-p6-handoff-postrun-20261214.md)已完成。有库两槽均继承，四槽均正式送筛，全部未过。三个 C 实跑草稿，两个在决定前读到目标，零个自跑基线。没有达到[预注册](docs/experiments/v0.5/v05-p6-handoff-preregistration-20261214.md)的同 C 实施链或严格改判。不要续跑本批。
2. [四槽真实诊断及两阶段双评](docs/experiments/v0.5/v05-p6-choice-postrun-20261215.md)已封存。最早 C 决定见证 0/4。配送有跨尝试实质接续及同版公开改善，缺少决定前完整实收和外显依据。装载两槽已达本单下界，主动结束有据。下一项[离线优化](docs/planning/v0.5/v05-p6-choice-readback-20261215.md)已核对原轨迹。若接入可选回读，脚本与 checker 分开验证，不改变已封存对照。

## 何时收官

按原标准独立报告 E1、E2、E3、E4、成本和全部失败。完整的负面或不确定结果可作阶段判断。共享故障停批仍缺完整对照。独立性未知时保留未验证状态。最终验收后才合并。当前开发线为 `codex/v0.5-dev`。

历史授权和历次工程验证可用 `git show d41e12b8:scion/TASK.md` 查阅。实验事实以[逐批记录](docs/experiments/v0.5/README.md)和冻结原件为准。
