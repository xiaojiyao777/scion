# P6 实测通过后，怎样看出研究者作了选择

2026-12-29 北京时间 · [本批终态和独立双评](v05-p6-decision-pilot-postrun-20261228.md) · [V3](../../../design/scion-architecture-v3.md) · [提交前的接口和验收](../../../design/v0.5/v0.5-p6-research-choice.md) · [研究决策评价](../../../design/v0.5/v0.5-p6-research-decision-assessment.md)

**先保留立即提交的权利。下一步要检验的是，同一稿件仍然可以提交时，一项可信的反证能否改变 agent 的算法判断和实际选择。** 本轮重查 24 槽原始请求与两票，另做离线机制验证。旧分、旧实验、原有失败和正式评价全部保留，未启动真实模型研究、252 槽正式对照或 P7 确认。

## 为什么通过后就提交

[逐次复算](v05-p6-ready-audit-20261229.md)把 828 次请求连到首次收到的结果、同次响应、后继请求和接受记录。53 个代码会话里 49 个做过开发测试。54 次主机检查都通过，6 次作者自己的反例测试失败。余下 48 次同时通过，47 次收到即 ready。另有一个未获准的 ready。以下以提交机会为单位，同一槽中的多次机会并不独立。

|对常见解释做的检查|原件支持到哪里|
|---|---|
|是否被调用上限逼到最后一轮|仅 05、06 两次在最后一次物理调用。另有四次未余开发测试。其余 42 次按计数仍容得下改稿、复测、取得结果，41 次当轮提交。墙钟、执行预留、实验价值及 agent 对余额的可见范围另计。|
|提交前是否已经对照完整算法|47 次对应 C 从未调用公开观察，其中 31 次具备公开权限。38 份探针出现求解器调用语法，不能断言没有实验，也无法单凭语法或 passed 认定同预算两棵源码都跑过。完整公开对照只在一个 C 出现，该 C 最后放弃。|
|再加一个反例是否总有价值|42 次都只剩一次测试。在现稿上追加反例若失败，原可执行值会被否决，修好也没有再测名额。用公开观察对照不会触发此否决。原正式模式的普通轮没有提前放弃。选择尽早送筛有实际理由，原响应只有动作，无法反推内心动机。|
|H 提出过预测，能否算 C 已经掌握|[逐项交接](../../../experiments/v0.5/p6_hypothesis_transfer/README.md)显示 53/53 收到获批效果描述，完整预测与完整反证条件在 C 首次结构化请求中分别为 0/53。部分语义可能已传入。只有槽 10 的 H 主动交接一组观察，C 后来匹配一次。A 臂的 17 次 C 也没有 B/C 的独立题干和调用余额。|
|推迟提交会不会更好|47 个立即提交的候选首筛 8 过、24 扩、15 未过，后来 9 个晋升。一次延迟提交也晋升。既有成功也有失败，单一延迟样例无从估计推迟的收益。晋升不代表独立数据收益。|

应同时关注两个时间尺度。一位 C 可能合理地把比较交给正式 Protocol。只有在后继 H 获得新研究机会、读取信息并据此改变下一步时，才能沿后一条路径取证。[原评审](/home/clawd/research/scion-experiments/v05-p6-decision-review-20261228/final-report.md)记录的 29 次后续 H 中，26 次有正式历史索引，17 次读明细并在提案依据中引用。8 次有旧会话材料的机会，3 次读正文，2 次影响具体实现。这里有真实的实现经验传递，仍缺实测推翻本人解释后的行动。不能以正式成绩回填较早 C 的认知，也不能将 H 的问题和 C 的动作拼成同人改判。

## 为什么不能用原两个数直接决定扩样

[只读复核](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/ceiling.json)得最早有据判断 A、B、C 依次为 7/8、8/8、8/8。23 个共同主引有 22 个在第一次 H 已出现。两个比较各 8 对，共用 B，15 个已知配对都是两侧 1，另一对因主引不一致而未知。按本批对照臂得分固定，B−A、C−B 的最大正向差分别为 12.5 和 0 个百分点，均小于原门槛 20 个百分点。新任务可能有不同分布。两位评审又各自猜中 24/24 槽所属的处理臂。扩大同类样本可以减少抽样误差，不能让已在早期满足的指标重新响应后续选择。

原严格改判 0/24 要求意外实测、本人明确修正及更晚的不同动作。符合预测且据此提交、预先想好分支并当轮改稿，都可能没有这个见证。若对照使用“通过可提交，失败被 veto”，改动也可能只是被迫执行。两项原指标均有意义，各自只回答其中一个问题。保留旧合同，不给原卷补投新票。

新的一次评审先固定机会和两种可行动作，再分别回答以下问题。

1. **研究者自己选了什么实验。** 两名评审先看去标签的测前片段，分别锁定本人预测、两个可区分结果和相应行动。不能从结果倒推。只提出问题、没有预言、未做实验、没有获得结果均单列。
2. **该结果支持哪项取舍。** 对账受测输入、种子、源码、预算、可行性与实收全文，依据主张范围另核所需轨迹。两位独立评审再看行动和实际生效记录。满足测前条件且当轮提交可以成立。测试失败后被迫修稿、只写更长说明、重复测试、改变措辞都不能单独成立。
3. **如果结果相反，动作是否不同。** 在两种行动都允许的预分配配对中检验。永远提交、永远修改、方向刚好反过来都是负控。条件不齐、veto 不对称、不同输入或同向信号不能证明敏感。有效取舍、跨条件反应、本人改判及独立算法成效分别报告。不能把四者相加。
4. **有多少次机会真的发生。** 全分配表保留失败、未运行、未知和无机会。先报全分配结果，再报机会子集，分母为空时不可估。双评须定位同一测前原文、结果和实际行动，先封各自判断再对照原件。保留猜组和暴露线索，不能承诺完全盲评。

## 本次改动与离线验收

[两项能力](../../../design/v0.5/v0.5-p6-research-choice.md)各自默认关闭。没有改变 H/C 个数、研究历史权限、反例 veto、ready、Contract、Verification、Protocol 或 Decision。没有复制 H 的私人研究依据，没有要求发言、重测、等待或改口。

- D1–D4 覆盖[可选附言](../../../scion/proposal/code_decision_notes.py)与[有界会话](../../../scion/proposal/code_research_session.py)。C 可以在原动作里表明测前想法或测后依据。按原始响应计费，只在本 C 用户区留存已执行动作的原话。成功 ready 当场导出相同补丁。附言和研究材料分开，畸形附言拒绝动作，合法文字仍按不可信数据处理，试探失败后仍需换可执行值并重测。
- D5–D8 覆盖[成对观察](../../../scion/observation/matched_observations.py)与[会话权限](../../../scion/observation/session.py)。由 C 自选顺序及条件，第一侧在当前编辑基线或当前稿上跑，第二侧按第一侧原件匹配。各走原隔离求解和独立检查。一次模型应答最多四个公开动作，最多两次主体、两次检查、两次读取。仍要核对下一成功请求收到什么。已知计数不足在第一侧前失败，动态余量重查。第一侧截断不跑第二侧，后一侧故障不抹第一侧。正式与调查模式均处理侧间停止。
- D9 使用[提交审计](../../../experiments/v0.5/p6_ready_audit/replay.py)、[交接复算](../../../experiments/v0.5/p6_hypothesis_transfer/audit.py)及[校准工具](../../../experiments/v0.5/p6_decision_assessment/assess.py)。结构化示例票仅校验时序、引文、配对、行动生效和未知处理。对原始自然语言的理解、可信反例和自主性的判断仍需独立评审。没有进行新的真实双评。

### 实际走了两条路，终态完全相同

[四个受控会话](../../../experiments/v0.5/p6_choice_signals/README.md)均使用同题同一稿一，先提出“总量不变则目标不变”。对两个公开输入分别做一次基线与草稿配对。每对的两版都给出了相同可行目标。改变的是订单条件。选择代码只读实收的两组数值。[16 次求解与独立检查的记录](/home/clawd/research/scion-experiments/v05-p6-choice-signals-20261229/record-01/results.json)全部保留。

|同一问题的输入变化|对照时的实收与决定|干预时的实收与决定|
|---|---|---|
|CVRP，改变需求分布|距离 44→44，第 7 轮立即提交稿一|距离 44→84，第 7 轮改为复核路线容量，第 9 轮提交稿二|
|仓配，改变订单分箱|费用 1800→1800，第 7 轮立即提交稿一|费用 1800→3300，第 7 轮改为复核车型容量，第 9 轮提交稿二|

四次的终态都是 ready。只看最终动作会把两次按证据换稿的行为丢掉。预测、决策规则及改动预先写好，开发测试是脚本替身，稿二没有再次公开求解。解释和修订同轮发生。该组只证实数字能送达、选项合法、换稿生效。不能算同输入反事实、模型自主改判或改后算法收益。确定性求解若输入和全部条件相同，不能靠计时波动凑一对相反结果。相同输入下相反信号的配对只用于合成负控。

### 端到端验证暴露的另一层失败

[两题原生 CLI](../../../experiments/v0.5/p6_decision_assessment/README.md)只替换模型应答，执行真实开发检查、两侧求解、独立校验、原有正式隔离和 Verification。两份可行目标相同是保留原稿的预定条件。CVRP 两侧都无超车、距离 15、两车，仓配都是零拆分、费用 800。按两次原观察和一次配对分别演练，CVRP 在第 12 和第 11 个请求收到最后结果并提交，仓配在第 13 和第 12 个请求提交。配对每题省一次生成请求，公开计算和读取次数相同，不能称为研究增益。

[首次整批演练](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04.log)18 通过、1 失败。仓配配对稿在公开测量后有效提交，正式 V8 同种子复验的规范化解和目标不一致，[验证拒绝](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run04/test_originals_scion_tests_tes3/B/metrics/v8_failure_12162178569396853.json)，未进首筛。脚本下一 H 预期首筛历史，因而意外退出。[原条件另开目录](/home/clawd/research/scion-experiments/v05-p6-decision-assessment-20261229/run05.log)19 项通过，四稿各进一次首筛。都保留，不能认定仓配稳定性已经解决。两次正式状态与研究选择分栏，评审包不带正式结果。

独立复核发现改稿成功且稿号递增仍可能原样重发。按[补充验收](../../../design/v0.5/v0.5-p6-research-decision-assessment.md)改查实物，二读补足去标识的输入、预算和版本差异，重验了上述八份演练原件。未增加真实求解。仅有新代码结构仍需审查其算法意义。

## 下一步的判别条件

优先找两种合法行动都有理由且能得到稳定不同结果的公开新问题。在相同预算下先排除计时漂移与答案泄漏，再检查独立评审能否在隐藏工具名和正式成绩后分清机械与有依据的提交。若需要改变题目、计分或盲法，先另行冻结。保留旧批次的原分和旧失败。

真实机制诊断应固定相同的 O/M、角色可见范围和数据，交叉分配附言与配对两个开关。只多写了理由说明表达变化。只多跑了一次成对测试说明取证成本下降。两组观察相同却出现不同决策，要复核其测前判据和可用行动。若追加对照仍不出现，再单独检验作者自选交接判据或额外开发名额，避免同时改变激励、角色职责和工具。所有活动都保留立即提交和有据维持原判断的权利。

原 252 槽仅为旧量表在本批上的规划上界。新终点需要自己的机会率、配对不一致率、缺失处理、效应门槛和精度规划。当前 E3 两项仍为 `incomplete`，P7 I9e、E4 和原 CVRP 科学目标仍待证。


## 验收记录和复算方法

[离线记录目录](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229)保留[时序表](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/ready.json)、[交接表](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/handoff.json)与[量表复算](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/final-ceiling.json)。原 pilot 执行树为 `898784a8`，终态与独立评审记录已在 `1f173d3f` 推送。新增改动只用于离线验收。

- [配对首轮](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/scion_p6_20261229_pair01.log)10 过 5 失败。测试夹具在同一控制器上开 H 关闭了原 C，且遗漏必要的编辑上下文。[第二轮](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/scion_p6_20261229_pair02.log)54 过 2 失败，默认 64 字节读页触发截断。成功用例显式申请足够页长，保留截断负例。旧配置测试的动态期望也要排除新默认字段，仍按旧记录逐字段比对。
- 独立复核发现正式模式未使用调查模式回调，故在真实 campaign 上另验外部停止。[专项首轮](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/combined01.log)211 过 1 失败，侧间检查中新增的留存故障在原检查次序下漏过，[故障用例](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/retention-before-fix.tar.gz)另存。将故障检查放在回调之后，保留首侧并禁止第二侧启动。[最终专项](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/combined02.log)212 项通过，含 121 项会话和运行时、33 项时序、25 项交接、13 项信号和 20 项评价校准。未将多次回放计为新增样本。
- [旧 pilot、矩阵和证据](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/legacy01.log)124 项、[两题旧三臂 CLI](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/legacy-cli01.log)2 项、[离线代理故障慢测](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/proxy01.log)2 项通过。新增脚本、测试和匹配模块通过 Ruff 和格式检查。修改的既有 Python 文件[与提交前相比](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/ruff-delta.json)仍有 16 个历史静态提示，未增加。

[项目默认回归](/home/clawd/research/scion-experiments/v05-p6-choice-offline-20261229/core01.log)通过 4,041 项，默认排除的 2 项慢测另跑通过。默认套件开始收集后，另加了配对截断时的附言、侧间余量与留存故障用例，并调整了故障检查顺序。这些改动以最后的 212 项专项为准。套件有重叠，不累加。

在仓库根目录用以下命令重验专项。仅使用公开夹具、本机脚本和原件。未指定原件时有些复算会跳过，不能把跳过当成实证。保留目录不能用于 pytest 临时工作区。

```bash
E=scion/experiments/v0.5
S=scion/scion
R=/home/clawd/research/scion-experiments
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$E/p7_research_custody:$E:scion:."
export SCION_DECISION_PILOT="$R/v05-p6-decision-pilot-sol62-20261228"
export SCION_DECISION_REVIEW="$R/v05-p6-decision-review-20261228"
export SCION_DECISION_REHEARSALS="$R/v05-p6-decision-assessment-20261229"
export SCION_CHOICE_SIGNALS_RECORD="$R/v05-p6-choice-signals-20261229/record-01"
"$PY" -B -m pytest -q -p no:cacheprovider --basetemp="$(mktemp -d)/tests" \
    "$S"/tests/test_{paired_observations,code_decision_notes}.py \
    "$S/tests/unit/proposal/test_code_research_session.py" \
    "$E"/{p6_ready_audit,p6_hypothesis_transfer,p6_choice_signals} \
    "$E"/p6_decision_assessment/test_{pilot,assess}.py
```
