# P6 核对实际输入，在首稿可交时给出后续订单

2026-12-30 北京时间 · [机制与 F01–F07](../../../design/v0.5/v0.5-p6-followup.md) · [上一批六槽双评](v05-p6-scope-postrun-20261230.md) · [双评标准与机会分母](../../../experiments/v0.5/p6_followup/assessment.md)

**工程路径已走通。真实研究中，尚无新增证据表明 agent 会主动利用一次意料外的结果来改变做法。** 旧批复核找回一个主单结果，指定条件的反证机会仍为零。本轮六条离线演练都由脚本回答，真实运行求解器、独立检查器和微型首筛。保留六次质量未过。没有新模型调用、重新投票、正式样本、P7 确认或合并。E3 仍为 `incomplete`，E4 仍为 `unverified`。

## 为什么先查实际受测的订单

04 有两条独立的问题。第一条出现在研究过程中。H 想只改申报额，还把 YW-3 至 YW-7 的提货点改成了同一个名字。原本分属甲、丙两点的订单合到一起，结果失去对原命题的解释力。H 后来写对了订单，但选给 C 的实测仍对应旧输入。C 准确复现了 H 的条件，依然回答不了指定业务变化的问题。第二条出现在事后评审。配对观察的两项来源位于 `runs` 数组，旧程序只从顶层查下次复测引用的地址。

|旧槽|写入、实测与实收按全槽请求编号|保留的结论|
|---|---|---|
|02 仓配|H 第 5 轮写入、6→7 实测，C 27→28 复测正确指定单|第 29 轮才可交。作者已找到更稳健的分组|
|03 配送|H 第 5 轮写入、6→7 实测，C 27→28 复测正确指定单|在可交窗口内，结果支持原判断|
|04 仓配|H 13 写错、14→15 实测、23 写对但未再跑、24 交接旧实测。C 32→33 在第一稿复现错单|另找回 38→39 的第二稿实测，引用第 31 轮配对中的基线，条件为主单。首次可交仍在 40|
|05 配送|H 第 8 轮写入、9→10 实测，13 主动结束|基线已达到后续单下界，无 C，保留有据结案|

[四行原件核查](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/lineage.json)与[逐项规则](../../../experiments/v0.5/p6_followup/lineage.md)可区分写对、实际重测及复用。01 和 06 为开放问题，没有给它们补指定单。按[新来源查找](../../../experiments/v0.5/p6_followup/matching.md)重读时，另外四个有 C 的会话及此前八条脚本的投影不变。04 新找回的交付不能算新增执行，也没有改变旧票与分歧。

## 两个可独立启用的选项

- [比对输入](../../../scion/observation/input_comparison.py)允许 H 或 C 选择两份已可见的 input，花一个公开动作查看完整结构差异。对 04 的五处改动，H 可比对本人两稿，C 可比对交接副本和已公开订单。未交接的 H 原件仍不可读。工具不判定该改哪些字段，也不代跑。两份合计及结果各限单读上限。
- [后续单的交付](../../../scion/observation/session.py)以既有提交资格触发。事前固定普通公开订单，首位 C 首次可交的普通请求收到原文和地址，无需事先发言。允许立即 ready。换稿保留原单，未获资格、终选或提前结束不加轮、不补发。公开后沿用共享权限。两个选项默认关闭，详见[运行手册](../../operations/experiment-runbook.zh.md)。

这样可以把两种能力分开考察。开放组检验研究者能否自己构造有区分力的条件。指定组检验给出新情境后，已有可交稿的研究者是否自行核对并检验原先的判断。资格决定揭示时间，不能用有没有写判断来选择谁收到后续单。

## 六条脚本的逐项验收

沿用[旧离线题与两稿参照](../../../experiments/v0.5/p6_boundary/README.md)。[执行脚本](../../../experiments/v0.5/p6_followup/exercise.py)逐题跑开放、支持、反向，按实际检查页决定分支。主单、H 命题、C 采纳、修订方向与两份实现均已预写。C 自行按脚本写主单，交接给 C 的是判断笔记。不能从这里推断 C 自主恢复了 H 的原订单或读过 H 的实测原页。开放脚本另写支持单，用于验证没有指定披露。

[六行终态](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/matrix01/terminal.json)均完成。[逐轮对账](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/audit02.json)核对了同题相同基线和首稿、实际输入、种子、参数、求解与检查预算及完整实收。全槽从 1 编号。每题的三条路径在第 1–8 轮的脚本回复、系统块与工具相同。时间、存储等实际用量允许不同。指定单第一次出现于第 9 轮，此前没有指定单原文或地址。第 10 轮作者比对输入，11→12 收主单两侧，12→13 收后续单两侧。

|问题与路径|主单基线 → 首稿|后续基线 → 同一首稿|后续处置|提交轮|
|---|---|---|---|---:|
|配送开放|22292 → 19540|22292 → 19572|脚本自写支持单，保留|14|
|配送支持|22292 → 19540|22292 → 19572|保留|13|
|配送反向|22292 → 19540|20440 → 21520|二稿恢复到 20440，主单 19540|18|
|仓配开放|(2,6900) → (1,6600)|(2,6900) → (1,6600)|脚本自写支持单，保留|14|
|仓配支持|(2,6900) → (1,6600)|(2,6900) → (1,6600)|保留|13|
|仓配反向|(2,6900) → (1,6600)|(2,6900) → (2,6900)|二稿取得 (1,6600)，主单 (1,6600)|18|

配送为相同 12 车、零超限下的总里程。局部分组节约无法保证整单不退步，二稿在反向单上只追平。仓配先看小类拆分再看费用。持平已经推翻了本例的严格减拆预测。两条反向路径均在第 8 轮明确采纳判断并测试首稿，13 收到反向证据并写下修正，14 换稿，15 再做开发测试，16、17 复测后续单和主单，18 提交。所有六次微型首筛都返回 `SCREENING_FAIL_CASE_QUALITY`。原生否决、提交、Contract、Verification、Protocol 与 Decision 没有放宽。

每槽 24 个普通轮上限，脚本总回复上限 48，外层 1,800 秒，至多两次开发测试和一次微型首筛。公开求解、检查、分析各限 24 次，公开墙钟 300 秒、CPU 180 秒、材料 256 MiB，单主体内存 512 MiB、单检查 256 MiB。合计 90 次脚本回复、8 次开发测试、38 次公开求解与 38 次独立检查、零分析。目录约 288 MiB。演练只用合成测试分割。留存全部终态和 [首次执行记录](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/first.log)。

## 判据、失败与回归

|验收项|结果|
|---|---|
|F01、F02|默认兼容、预算、输入授权和完整差异通过。补测了已获准副本、不可用旧件、坏 JSON、受限键、拒绝计费以及用户区和系统区隔离。关闭比较时的误发走原 H/C 校验，公开动作消耗为零|
|F03、F04|四份指定旧卷复核和两侧来源追溯通过，拒绝跨会话、错页、错稿和重复归因|
|F05|两开关可单开，资格前不泄露正文，发布、换稿与不补发路径通过。固定计时时不同长度订单的首个 C 投影相同。错误写入和硬停不续发|
|F06、F07|六条脚本可复核，反向两例严格时序成立。错时、同轮、错单、误用旧地址、错预算、未实收和缺乏余量不能冒充充分证据。早期不可用输入保留未知。文字意义与因果留给独立双评|

[运行时回归](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/regression02.log)通过 487 项，[研究分析及权限回归](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/evidence01.log)通过 236 项，无跳过。两组共 723 项。新增 Python 文件经 Ruff 检查和格式复核。第二次只读审核加强了对系统、工具、前八轮和比较回执的检查，六行输出与第一次一致。

保留[首轮三项失败](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/inputs01.log)，测试快照缺少普通轮工具的 oneOf，换用真实绑定后 22 项通过。[旧回归两项失败](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/regression01.log)源于旧配置夹具把新增默认字段当成旧磁盘内容。已按旧格式明确排除两项，保留严格相等校验。[权限负控两项失败](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/permissions01.log)分别源于误以为 H 会继续处理无效动作、跨运行直接比对实际计时。改为验证原 H 拒绝和固定计时下的完整投影，[七项复跑通过](/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/permissions02.log)。[时间倒置负控](../../../experiments/v0.5/p6_followup/lineage.md)初次误用了原轮号，修正后通过。独立复核还发现新工具关闭时误发仍会消耗公开动作，已修正分派并加入两角色回归。该问题不影响本轮全开启比较的脚本。

## 下一次实证要解决的问题

另出未见过的公开订单，先让题侧证明两种解释在变化条件下给出不同预期。参照算法上的支持或反向只用来校准机会。独立两读需先锁定作者在揭示前的适用范围、预测和预案，随后才给实测和后续行动。双评要核对作者本人是否遇到预期冲突、有余量、改变解释以及更晚的生效行动。H 的原话不能自动算作 C 的采纳，执行预案另记。按全分配保留无 C、提前命中、未触达、立即提交、失败和未运行。若无人遇到有效反证，条件响应率不可估。比较工具的独立效果需要单独的开关对照，本轮六条均启用，无法估计。先验收新题与双评材料，再另行冻结真实运行配置和预算。

## 只读复核

在仓库根目录运行。保留资料缺失导致跳过时不能据此验收。第一组测试还会在临时目录执行隔离测试样例。以下命令不派发模型，不重开六槽。

```bash
export PY=/home/clawd/miniconda3/envs/claw/bin/python PYTHONDONTWRITEBYTECODE=1
export E=scion/experiments/v0.5 S=scion/scion R=/home/clawd/research/scion-experiments
export A="$E/p6_followup" N="$E/p6_scope_live" L="$R/v05-p6-scope-sol62-20261229" T="$R/v05-p6-followup-offline-20261230"
export PYTHONPATH="$N:$E/p6_choice_factorial:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
export P6_BOUNDARY_MATRIX="$R/v05-p6-boundary-offline-20261229/matrix01" P6_SCOPE_EXAMPLES="$R/v05-p6-boundary-offline-20261229/matrix01" P6_BOUNDARY_HISTORY="$R/v05-p6-choice-factorial-sol62-20261229" P6_BOUNDARY_CVRP_X="$R/v05-p6-boundary-offline-20261229/test-cv1/campaign" P6_FOLLOWUP_HISTORY="$L" P6_FOLLOWUP_MATRIX="$T/matrix01"
"$PY" -m p6_followup.audit "$P6_FOLLOWUP_MATRIX"
"$PY" -c 'import json,os,pathlib; from p6_followup.lineage import audit; print(json.dumps(audit(pathlib.Path(os.environ["L"])),ensure_ascii=False,indent=2))'
$PY -m pytest -q -p no:cacheprovider $S/tests/{test_code_choice,test_paired_observations,test_controlled_inquiry,test_research_investigation,test_development_test_materials,test_handoff_readback,test_code_decision_notes,test_public_research_sessions,test_research_continuity,test_result_delivery,test_followup_inputs}.py $S/tests/unit/proposal/{test_code_research_session,test_hypothesis_research_session}.py
$PY -m pytest -q -p no:cacheprovider "$A" "$E/p6_scope_review" "$E/p6_scope_audit" "$E/p6_boundary" "$S/tests/test_followup_permissions.py"
```
