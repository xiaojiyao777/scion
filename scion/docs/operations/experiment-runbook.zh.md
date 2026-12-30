# Scion 本地实验、回溯与留存手册

## v0.5 运行与恢复

2026-12-30 北京时间 · [项目入口](../../../AGENTS.md) · [当前状态](../status/current-state.md) · [实验索引](../experiments/v0.5/README.md)

[P6 输入比对与后续单交付](../experiments/v0.5/v05-p6-followup-offline-20261230.md)已完成离线演练。用[只读审核](../../experiments/v0.5/p6_followup/audit.py)核六条轨迹。复现演练另用新空目录，禁止把脚本回复或微型首筛计入实证。旧 04 独立检查的第二稿补项仅属主单。

[P6 六槽订单](../experiments/v0.5/v05-p6-scope-postrun-20261230.md)已完整结算、两读封卷。按[只读复核](../experiments/v0.5/v05-p6-scope-postrun-20261230.md#只读复核)检查原件、两份独立票和 04 的输入、实收与复测。不要重新准备、探针、派发、制卷或改票。保留甲首份终票的引用格式拒绝和更正，以及 04 已更正输入未重新测量、评审投影缺项的证据。

[同稿后续订单的离线验收](../experiments/v0.5/v05-p6-boundary-offline-20261229.md)已完成。按[只读复核](../../experiments/v0.5/p6_boundary/README.md)对账脚本矩阵、反向检查页与旧槽交接。复现用新空目录。不得把内存交换的页当原件、给旧槽补评，或把微型首筛计入正式样本。

[P6 八槽公开诊断](../experiments/v0.5/v05-p6-choice-factorial-postrun-20261229.md)已结算并独立双评。按[复算说明](../../experiments/v0.5/p6_choice_factorial_review/README.md)只读核对八行、封卷和逐槽物证。不要再次准备、探针、派发、制卷或补位。保留首次演练因评审说明改动触发的硬停记录和两个局部校准失败。

[12 月 29 日复盘与校准](../experiments/v0.5/v05-p6-research-choice-offline-20261229.md)仅对旧原件只读复算，在新目录跑脚本。不要把示例票送进原结算，不要按旧主分规划上界启动正式研究。下方列出新增的[C 选项](#c-的研究选择)。

[P6 24 槽公开 pilot](../experiments/v0.5/v05-p6-decision-pilot-postrun-20261228.md)研究与双评均已结束。三个进程均已退出。按[原启动记录](../experiments/v0.5/v05-p6-decision-pilot-launch-20261228.md)只读核对终态、24 行处置、四份封卷、引文审计和规划结果。不得重启、补位、重复探针、制卷或派评。

[P6 持续判断与正式三臂](../experiments/v0.5/v05-p6-research-continuity-offline-20261227.md)完成离线验收。按[复算入口](../../experiments/v0.5/p6_decision_offline/README.md)在新临时目录检查脚本演练。预置的第二次 H 故障是测试终点，不计代理故障。24 行表未绑定真实执行树，不能作为实跑命令。真实批分开统计本人改判、跨角色核验、放弃者发表与后继使用。

[P6 自主反证与接收对照](../experiments/v0.5/v05-p6-falsification-postrun-20261227.md)已按条件排程结束，双评封存。按[只读复算](../../experiments/v0.5/p6_falsification_review/README.md)重核 execution_stop、conditional_schedule_complete、16 位原表、选材、实际交付、计量及原始票。09–16 全部为 no_eligible_publication，保留全表 incomplete，不能补派或算作复用失败。禁止重探针、准备、续跑或重建评审阶段。

[P6 离线校准](../experiments/v0.5/v05-p6-evidence-calibration-20261227.md)仅按分项入口复算[五卷原票](../../experiments/v0.5/p6_revision_calibration/README.md)、[两题及交付](../../experiments/v0.5/p6_discrimination/README.md)和[判断传播](../../experiments/v0.5/p6_note_reception/README.md)。保留中止目录，区分 checker、完整解和整件诊断。不能用评测侧原件回填研究者的实收。

[P6 四前序十二后继](../experiments/v0.5/v05-p6-inquiry-launch-20261227.md)按[单项分配](../../experiments/v0.5/p6_inquiry_live/design.md)和[资源停批](../../experiments/v0.5/p6_inquiry_live/limits.md)执行完毕。[两轮双评](../experiments/v0.5/v05-p6-inquiry-postrun-20261227.md)已封存。仅按[只读复算入口](../../experiments/v0.5/p6_inquiry_review/README.md)核原始终态、权限、源码、交接副本、完整票和正式结果。禁止重探针、补位、换模型、重建评审阶段或续跑。

[P6 三项新选项](../../design/v0.5/v0.5-p6-controlled-inquiry.md)已完成[离线验收](../experiments/v0.5/v05-p6-controlled-inquiry-offline-20261227.md)，默认关闭。逐项核对 `matched_observations`、`public_abandon_note`、`counterevidence_guidance` 及各自前提。保留每次原响应、展开请求、公开状态、输入、执行树、原检查、交接副本及其索引、P4 原件和实际后继请求。审计 reason 留在评测侧，禁止把轨迹、校准样例或参考答案打包进研究材料。启用配对时完整留存来源各侧，避免清理后只能证明单侧执行。不得将脚本校准视为真实研究授权。

[四前序八后继终态与双评](../experiments/v0.5/v05-p6-transfer-pilot-postrun-20261227.md)已完成。冻结日目录名为 20261226，北京时间 12 月 27 日结束。按[只读复算入口](../../experiments/v0.5/p6_transfer_review/README.md)核终态、预留副本、P4、隔离原件、实收、交接、草稿与四份独立评审记录。准备快照保持 prepared。不要调用启动、制包、封卷或复测运行命令。公开复测只按[原说明与脚本副本](../../experiments/v0.5/p6_transfer_review/replay.md#只读复核)核回结果。该批不续跑，零确认额度。

新计划若使用 [I9 逐格隔离](../experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)，在研究 `run` 和独立评测 `run_fixed_candidate_funnel.py` 各自的命令中明确 `--isolate-formal`。默认命令仍走本机路径。固定入口 `--check` 只核准备，不代表隔离可用。预先用合成标记和公开数据验证权限、限制和故障停止。按调用逐项核对私有 `formal_execution/` 的请求、原始输入、文件清单、资源和结果状态，另保留正式套件及其数据、两侧完整树和指标。隔离缺失、额度或留存失败，保留中断前的处置及未运行项，按注册规则停止。勿关闭开关后重试，勿把审计目录导入研究。未核研究全程曝光、抽样和独立保管前，不得宣称独立性。

1. 从对应研究的预注册确认目标、实际源码、环境、模型和调用策略、问题权限、输入隔离、命令、停止顺序与预算。核对当前 Git、进程、存储、账户与生成路径，避免在输出中披露凭据。开发助手的型号与研究模型分开。模型列表和短探针各自只能证明当时的有限事实。
2. H/C 正式入口仍为仓库根目录设置 `PYTHONPATH=scion:.` 后调用 `python -m scion.cli.main run`。明确 formal_target 或 investigation、O/M、物理调用与外层墙钟。按注册的实际命令逐行执行，不从旧示例复制上限。共享代理的停批选项和零重试须在冻结命令中逐项核对。[共享代理工具](../../tools/p6_shared_proxy.py)
3. 区分代理、agent、公开执行和正式阶段各自的状态。低频监控 terminal、实际调用、磁盘余量与留存。共享失败时按冻结规则停止，保留未运行行。局部拒绝、主动结束、耗尽和已晋升后耗尽分别计数。终态禁止续跑。P7 使用独立评测侧的固定候选流程，零 H/C 和生成请求。
4. 复算优先用原始分配和封存清单，避免以在线文件数代替分母。12 月 8 日批次有三种不同的保留方式，详见[副本及双评包](../experiments/v0.5/v05-p6-replication-postrun-20261212.md#12-月-12-日留存整理)和[故障原件](../experiments/v0.5/v05-p6-replication-postrun-20261212.md#故障原件冷存与恢复)。全量轨迹或曝光采集前先复原对应路径。原生评审审计、原生分析和新材料诊断可以直接在现状下运行。
5. [旧版详细手册](experiment-runbook-v04.zh.md)保留 direct-v3 实例、H/C 到 Decision 排查和历史操作。v0.5 扩展按 [V3](../../design/scion-architecture-v3.md)、实际代码和具体冻结件核对。

## 12 月 26 日 P6 两题八槽

[终态与两阶段双评](../experiments/v0.5/v05-p6-loop-postrun-20261226.md)已完成。按[预注册](../experiments/v0.5/v05-p6-loop-preregistration-20261226.md)封存，禁止续跑。用[只读复算](../../experiments/v0.5/p6_loop_live/README.md#终态复算)核回原件、票和公开复测。运行树额外生成的字节码须按冻结源码复核。A 组亦有公开研究，查实启与检查点，勿把载体默认的零当成实耗。

新批准备时另查 [P7 逐格权限冲突](../../experiments/v0.5/p7_isolation_rehearsal/README.md)和[正式接入要求](../../experiments/v0.5/p7_isolation_rehearsal/integration.md)。显式隔离路径已在公开小例和研究侧脚本验过，默认本机路径仍有文件可见范围问题。不能以工作区复制、只读权限或公开沙箱结果推断正式执行独立。

## 公开结果与材料延续

仅适用于另行设计的新配置，旧批冻结件不变。[公开研究配置](../../scion/observation/config.py)包括以下独立布尔选项，省略均为 false。启用时沿用原公开研究预算。保持其余开关、可见文件、调用数与外层预算一致，逐个改变待测选项。

|选项|前提与请求|计数和失败|
|---|---|---|
|`note_readback`|O 开启。H/C 本人写 note 时可选 `read_note=true`，修订另用 `supersedes_ref`|成功写入后另计一次公开动作读首页，最多 4096 字节且不超过单读上限。完整才有可读原文。读失败保留已写原件，不算实收|
|`handoff_readback`|O 和 `matched_observations` 开启。C 普通轮对本次完整组用 `read_research`，参数 `handoff_observation` 为 C 所见的观察副本 ref|一动作读状态、请求和 checker 三页。文件数、集合和总字节限额均生效。无部分返回。另读输入，另选复测。按首次实收与实际稿号核对|
|`matched_observations`|O 开启。H 在获准导出或选择时可用 `handoff_observations` 选本次实测组。H 或 C 的 subject_run 用 `match_ref` 和 `source_role` 选择条件和版本，不可再填输入、种子、求解参数或限额|一次实跑。C 用完整交接副本或自己的实测。前侧需独立读取，选组不证明已读。不可见、缺件或原条件余量不足不自动换条件|
|`counterevidence_guidance`|O 开启且为 investigation。H 可在零正式额度使用。普通轮介绍自建输入、竞争解释、普通笔记和实测|只有用户文字，未强制预测、复测或改判。是否读过原检查须另查|
|`public_abandon_note`|M 开启，investigation 的正式额度为正。C 在已有放弃动作中可另附 `public_judgment`|发表计一次写入。普通轮另需提前放弃和 O，终选可仅开 M。审计 reason 不自动发布|
|`bounded_subject_diagnostics`|O 开启。完整解和 checker 不变。仅超限时先压缩诊断，仍过大则保留有边界的前缀和缺失区间|主体进程原输出上限照常执行。解和最小说明也装不下时仍可 OUTPUT_LIMIT。不能把省略诊断当完整遥测|
|`checker_readback`|O 开启。H 或 C 在自己的 subject_run 选择 `read_checker=true`|有效结果可另读该次 checker 首页。检查 `via`、ref、可行性及是否收全，不能仅看 valid|
|`script_readback`|O 开启。本人写 script 时选择 `read_script=true`|只读该次脚本首页。与 checker 各自最多 4,096 字节且不超过单读限制，另计一个公开动作、读成本和提示成本，不加模型轮次|
|`read_research_set`|M 开启。仅 H 获得顺序导航，可用 `read_research` 的 `pages` 选择原可见页|至多 8 页，受集合、文件和单读总字节限制。整组一项动作，坏页整组失败。目录过长退回完整索引，不为 C 扩权|

核对同一条记录要看原动作、对应版本和 checker、同会话实际成功收到的用户数据块，再看修正和下一行动。读失败不消除已完成的实测，耗尽不补发。依次参考[交付演练](../experiments/v0.5/v05-p6-result-delivery-offline-20261226.md)、[跨会话复算](../experiments/v0.5/v05-p6-continuity-offline-20261226.md)及[原件验收命令](../experiments/v0.5/v05-p6-research-loop-offline-20261226.md#复算方式)。评审、对账表和独立面板禁止进研究侧。

[P7 新方案](../../design/v0.5/v0.5-p7-prospective-isolation.md)只对新研究适用。须在研究开始前确定抽样规则，在全批终态、双评、提名、比较器和预算锁定后才获取独立随机输入。两块确认数据同时封存后才能考虑首次求解。[离线工具和权限探针](../experiments/v0.5/v05-p7-prospective-offline-20261226.md)仅验证合成记录和局部边界。任何历史或当前缺证按各自合同留档，不能据此启动确认。

## 12 月 19 日 P6 独立后段

第三批原进程已人工收尾。后段沿用原第 166–300 槽，原段终态不能代表后段进度。先读[分段规则](../../experiments/v0.5/p6_segment/amendment.md)和[现场记录](../../experiments/v0.5/p6_segment/README.md)。以下命令只读。

~~~bash
tmux list-panes -t scion-v05-p6-segment-20261219 -F 'dead=#{pane_dead} status=#{pane_dead_status} pid=#{pane_pid}'
/home/clawd/miniconda3/envs/claw/bin/python -B scion/experiments/v0.5/p6_segment/health_segment.py
~~~

原批的第 166 槽对应后段第 1 槽。后段独立使用[执行目录](/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219/operator/execution)，按段内序号记录准入、停止、冷存和终态。两段均已结束，禁止重启或再次派发。下节的命令仅用于前段历史核对。

[两段终态](../../experiments/v0.5/p6_segment/terminal.md)已包含冷存卷与公开评审树核对。按[分段评审复算](../../experiments/v0.5/p6_segment/review.md)核对共同原件根下各槽真实目录，保留原中断和后段处置。只读前段会错记 135 个未运行槽。过程记录、独立双评和 [P7 全分配交接](../../experiments/v0.5/p7_renewal_audit/postrun.md)分别验证。仅能通过固定入口预检的候选仍需核对全部历史曝光，不能把缺证行剔除。

## 12 月 14 日两项 P6 研究

先查[四槽 C 证据提示对照](../experiments/v0.5/v05-p6-choice-preregistration-20261214.md)与[正式第三批](../experiments/v0.5/v05-p6-formal-renewal-preregistration-20261214.md)。两项各有自己的冻结件、时钟、探针和双评，串行运行。四槽已结案，[双评和复算](../../experiments/v0.5/p6_choice_review/README.md)已封存。正式批两段都已结束。前段运行期间曾用[只读现场检查](../../experiments/v0.5/p6_renewal_audit/README.md)区分未结算槽、配额等待与已结算成本。不要另开监听、重启或手动跳过准入。运行中保持冻结的载体和依赖原样。下列检查只读，不发请求。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
ROOT=/home/clawd/research/scion-experiments
CHOICE="$ROOT/v05-p6-choice-sol62-20261214"
FORMAL="$ROOT/v05-p6-formal-renewal-sol62-20261214"
tmux list-panes -a -F '#{session_name} dead=#{pane_dead} status=#{pane_dead_status} pid=#{pane_pid}' | grep -E 'scion-v05-p6-(choice|renewal)-20261214'
df -h "$FORMAL"
df -i "$FORMAL"
for file in "$CHOICE"/operator/execution/{active-slot,batch-terminal}.json \
            "$FORMAL"/operator/{queued,not-started,admission,start-check}.json \
            "$FORMAL"/operator/execution/{batch-clock,active-slot,batch-terminal}.json
do
    if test -f "$file"; then printf '\n%s\n' "$file"; cat "$file"; fi
done
```

- [队列与额度规则](../../experiments/v0.5/p6_renewal/pacing.md)区分等待前序、未启动、探针失败、组间等待和实际运行。登记文件只说明等待已安排。若无正式时钟，核对前序四行处置、准入、操作日志与探针。若有活动槽而无新 campaign，查该组首行的额度、冷存与存储记录。启动前停止用正式根下的 `operator/stop-before-start`，正式运行中的人工停止用 `operator/execution/stop-batch`。
- 四槽终态且无活动槽后，在仓库根核对 `$CHOICE/private/postrun-exposure.json`。若尚未生成，执行一次 `PYTHONPATH="$CHOICE/source/scion:$CHOICE/source:$PWD/scion:$PWD" "$PY" -B scion/experiments/v0.5/p6_choice_live/qualify.py after`。按[双评规则](../../experiments/v0.5/p6_choice_live/rubric.md)保留每个 attempt 的 H/C 原件、提示实际可见性、同版草稿和主动结束。前序评分不参与正式启动。
- 正式批次终态后，按[组间冷存和还原](../../experiments/v0.5/p6_renewal/cold.md)核对清单、余量和停止原因，在仓库根运行 `"$PY" -B scion/experiments/v0.5/p6_renewal/cold.py --all-reviews`，核对公开树恢复通过后再组盲包。完整来源、曝光和 P7 另按原件范围恢复。压缩卷和已记录缺件继续保留，不按在线文件数判丢失。运行中不得另行压缩或恢复本批目录。

## 在本机核对入口

在仓库根执行。以下只查看命令与资源。运行和评审采用对应研究的环境。不要在冻结源码树下生成缓存。

```bash
export PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m scion.cli.main run --help
df -h .
df -i .
```

研究开始前记录完整起点、问题包、源码差异、正式数据和可读范围、seed、隔离、模型、资源与停止处理。每个 campaign 使用独立目录，不从历史终态恢复。显式导入只通过 P4 的公开材料路径。不要把旧工作区、调度状态或评审参考附给 agent。对新比较先核对真实 renderer 的可见差异，再按预注册运行。

## 当前公开订单与分析输入

准备只有一份当前订单、各组都可访问同一公开地址的任务时，用[单一订单题面工具](../../tools/p6_order_question.py)生成 `--research-input`。给出无地址的原问题、分配时声明的 ref、原始订单 JSON 字节、预检公开目录和 H 的结构化上下文。预检采用本次实际起点、配置和授权导入。生成后重新核对各组首请求中的题面、地址、可见文件和原始数据。保留历史同名输入供自主对照。多输入、无索引或分组权限不一致时另行明示共同决策对象，尤其正式 P6 的 O/M 全关臂不能依赖索引。不修改已冻结题面。

遇到分析 `INPUT_INVALID`，先查下一次请求的 `public_observation.tool_results`。若有 `limit_violations`，对照 `requested` 和 `maximum`。原件字节 `raw_input_bytes` 包含每次重复，编码后 `encoded_input_bytes` 包含按引用合并的 Base64 数据、键和 JSON 开销。两者各受相同上限。调整墙钟或输出配额不改变输入大小。引用错误无大小信息，其他输入错误也不能从原因码推断为超限。不要替研究者改样本或重发。见[两题离线复核](../experiments/v0.5/v05-p6-delivery-offline-20261214.md)。

## C 的研究选择

[提交前的可选研究](../../design/v0.5/v0.5-p6-research-choice.md)适用于已有 C 普通轮，正式与调查模式均可独立开启。旧配置不变。两项均不产生提交义务。

- `--code-research-limits` 的 `max_decision_note_chars` 默认为 0。设为 1–2000 后，C 可在已提供的 revise、test_patch、observe、ready 动作顶层带 `decision_note`。查原响应与后续本人用户区。成功 ready 当场结束，不能要求下一轮回读。私有文字不会自动发表。
- `--public-research` 的 `compare_inputs=true` 要求 O。H/C 自选两个可见 input 地址按先后比较。成功和拒绝都耗一个公开动作，原件合计及完整差异各须满足单读限制。结果只给结构差异，题方另核哪些字段影响业务。核对比较回执与真实实测输入，改写不等于重测。
- 同一配置可独立提供 `followup_input`，值为事先固定的公开 JSON 对象原文字符串。要求开启 O，采用 investigation，正式阶段额度大于零，并通过题侧输入校验。先在题侧查正式数据与历史排除，确保初始题面、fixture 和导入材料未含后续单。原文留存于 campaign 根目录 `followup_input.json`，不放进公开配置。首位 C 首个可交普通请求起，核操作者原文、公开材料和用户数据 `followup_input` 与 `followup_input_ref` 对应。仅披露一次，当前 C 普通轮持续可见。发布后沿用共享输入权限。首次无合格稿或只剩终选不补发。披露不扣作者动作，计材料和主机开销。区分未到达、失败请求、实收、主动比较和实际重测。两项默认关闭，详见[接口与失败路由](../../design/v0.5/v0.5-p6-followup.md)。
- `--public-research` 的 `paired_observations=true` 要求 O、`matched_observations`、`checker_readback`。C 有稿后可选 observe 的 `compare_sources`，按 `first_role` 顺序各调用一次 subject_run，分别自动读取一页 checker。动作上限四，主体和检查各二。对照两份原生请求及实物和下一成功请求中 `runs` 的两份读取页。若 `PAIR_INCOMPLETE`，先查哪一侧实际执行、是否截断，缺页或状态不可作完整对照。停止时保留已执行部分，不重开终态。只读复核必须按对应版本解析。

采用[代码决定扩展](../planning/v0.5/v05-p6-code-choice-design-20261214.md)时，在 `--public-research` 指向的配置内分别记录下列布尔值。省略均为 false。启用任一要求 `public_observation_enabled=true`、`--run-intent investigation` 和正的 `--formal-stage-limit`。M 独立。类型错误、缺少 O 或运行模式不合适会在派发前报 `OBS_CONFIG_INVALID`。旧批按其原配置复核。

- `code_evidence_guidance` 给 C 普通轮增加一段用户提示，说明证据来源、可比较的条件与提交时刻。没有自动交接或读取。按原权限，H 可在导出时选择同一次观察的 `public_request.json`、`public.json`、`checker.result`。C 按交接副本的新 ref 自主取用，亦可亲跑 base。对比时另查实收内容、源树、实际条件及草稿版本。
- `early_code_abandon` 允许 C 在普通轮用 `{"action":"abandon","reason":"…"}` 放弃此 attempt。理由 1–2000 字符，无首尾空白。未开公开判断时无其他字段。沿用原动作和调用上限。记 `RESEARCH_REJECTED / CODE_RESEARCH_ABANDONED`，不再请求终选，不进入正式阶段。理由不会自动变成给下一 H 的笔记。需要延续的内容可以在放弃前另写普通 note，并按 M 的可见规则核对。

另行启用[公开判断](../../design/v0.5/v0.5-p6-judgment-continuity.md)时，只在放弃分支可另写 `public_judgment.why`，可选 `claim`、`scope` 及当前可见的 `evidence_refs`。原 `reason` 必填。坏引用或错误格式不能降级为普通放弃。普通轮可在余量内修正，终选不加轮次。关闭后按 P4 的新地址逐件回溯。发表、下一 H 取得机会、实际回读、适用性判断及后续行动分列。

轮次用尽后的 `finalize_code_research` 仍用 `outcome`。成功 `ready` 仍直接导出，最新稿与反例 veto 不变。核算时分别记局部放弃、H 的 `conclude_research`、调用耗尽和故障。用[两题演练与四槽复核](../experiments/v0.5/v05-p6-code-choice-offline-20261214.md)检查原始处置，不以没有提交推断主动停止。

## 运行与故障

- 一次正式 Protocol 评价段对应一个 evaluated round。尝试局部拒绝可能转 fresh H，调用与时间仍计成本。把内层求解时限、物理派发、公开工作 CPU 和墙钟、外层预算分别记录。缺失 usage 保留未知。
- SDK 重试为零。每次物理派发都要记账。普通限流、明确 usage quota、真实鉴权失败与本地无可用账户有各自 typed 路由。明确额度耗尽沿 `PROVIDER_BALANCE_EXHAUSTED` 停止，不能以重试掩盖。
- 新的共享代理 P6 载体统一核对 `--provider-transient-retries 0` 和末尾的 `--stop-on-proxy-unavailable`。后者默认关闭。显式开启后，精确匹配的本地代理无账户 401 在最终派发触发 `BLOCKED_INFRA / PROVIDER_PROXY_UNAVAILABLE`，不能据此断定每次均耗尽额度。使用 [guarded_options 和 run_guarded_batch](../../tools/p6_shared_proxy.py) 保留既有逐行校验、原件、剩余 not_run 和停止原因。见[离线故障用例](../experiments/v0.5/v05-p6-replication-postrun-20261212.md#离线复现与验收)。
- 监控先读批次终态、最近槽位、保护线和组内处置，再看实际 H/C 与正式阶段。使用对应研究环境，将 CAMPAIGN_DIR 指向明确的单槽。不要直接打开在线原始数据库，避免产生 sidecar。以下命令用于已有自主研究目录。

```bash
"$PY" -B -m scion.cli.main inspect campaign --campaign-dir "$CAMPAIGN_DIR"
"$PY" -B -m scion.cli.main report summary --campaign-dir "$CAMPAIGN_DIR" --markdown
"$PY" -B -m scion.cli.main report failures --campaign-dir "$CAMPAIGN_DIR"
```

## 终态与留存

1. 用启动计划逐行对账，核对 `status.json`、`campaign_summary.json`、`research_history.jsonl`、`llm_traces/`、公开材料、`metrics/` 和完整树。按最后实际晋升与相应评价链核验提名，即使之后触发资源上限。保留差异与失败原件。
2. 研究组的结论、独立评分和算法确认分别封存。固定候选用 `run_fixed_candidate_funnel.py`，核对输入、实际完整源码、Protocol、Safe Features、Decision 与终态。确认独立人口、实际曝光及原始 comparator 后才解释收益。
3. 给后续审计保留正式输入与必要的实际树、引用原件、已公开投影和未运行处置。额外冷存要注明范围、可复原路径、字节和权限核对、空间保护线及回滚。已有批次的事后例外不自动延伸到新实验。
