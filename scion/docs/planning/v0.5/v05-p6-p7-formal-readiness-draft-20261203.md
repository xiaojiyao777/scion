# P6 正式研究与 P7 的离线准备

起草于 2026-12-03。记录正式题池检查、已知曝光、资源上限和提名交接演练。P5 最新八槽已满足 E2。正式 P6 的题池、样本量、模型和运行量已冻结，部署状态见下方正式分配与留存预检。离线核对使用零次 provider 调用和零次 solver。 [P5 E2 八槽结果](../../experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md) · [启动前离线结果](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-draft-20261203/private/readiness.json)

## 题池与曝光证据

沿用 12 道草案题，CVRP 和 Warehouse 的诊断、开放四层各有三题。用原生输入校验和纯 checker 复算六道诊断题的八份样例，检查可行性、目标与反例参考。六道开放题均留给 agent 自选可用材料、预测和区分性实验。它们继承 pilot 的同问题起点和 Protocol 作为草案引用。分配器可检查 `task_ref`、`family_ref` 和题目文件路径与 pilot 分离，正式题目与评审参考也使用不同路径。 [12 题清单](/home/clawd/research/scion-experiments/v05-p6-formal-task-pool-draft-20261201/task-inventory.json) · [原静态校验](/home/clawd/research/scion-experiments/v05-p6-formal-task-pool-draft-20261201/check-draft.py)

重新核对原调查职责四槽和 P6 pilot 24 槽。按原生索引、材料和每个已开始观察的记录补入可用与已执行来源。四槽有 12 次 subject 和 5 次 analysis，pilot 有 1 次 analysis。CVRP 四槽新构造的 24 客户原始输入既见于公开材料索引，也与实际 subject 输入及执行记录相符。已登记的旧正式文件按保守排除范围入账。最新八槽已冻结的题目正文也纳入，后续执行、生成材料与披露结果留待终态后登记。当前台账含 422 个普通文件路径和 137 种去重文件字节。 [四槽原始 24 客户输入](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/runs/slot-04/public_research/materials/000006.input) · [对应原生执行](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/runs/slot-04/public_research/observation-000005/record.json) · [pilot 原生 analysis](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/campaigns/14-block-0005-C/public_research/observation-000001/record.json) · [活动前既有曝光草案](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-draft-20261203/private/prior-exposure-draft.json)

在已登记范围内，12 题无完全相同的历史正文，八个诊断样例与已解析输入无归一化匹配。检查覆盖 JSON 字段排序、CVRP 相对坐标与节点顺序、Warehouse 订单顺序；部分 TSPLIB 或嵌入脚本的等价改写、锁单组别改名及题目语义重复仍需评测者审查。正式冻结时用实际选定的题目、完整起始源码、公开工具数据、正式 split 与 seed ledger 逐行复核。只有评测侧对两套独立面板做交叉核对，本次准备读取的 P7 私有 case 字节为零。 [题目曝光草案](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-draft-20261203/private/planned-question-exposure-draft.json) · [P7 私有人口与冻结规则](../../experiments/v0.5/v05-p7-private-confirmation-freeze-20261201.md)

## 正式规模的可行性

`b110b6b5` 的角色和动作提示调整只进入 `investigation` 的 H。P6 公开 pilot 与正式三臂均使用共同的 `formal_target`，其中 A 的 O/M 均关闭，缺少 `investigation` 的入口条件。E2 在 `investigation` 下的实际见证用于能力准入。P6 仍估计同一题池和 `formal_target` 下 O/M 对有证据研究结论率的影响，公开观察使用率按正式槽的实测报告。未来若干预三臂的共同生命周期或角色，需要为该比较单独建立前瞻设计。 [P6 干预与共同会话](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#1-三臂和共同会话) · [H 的角色分支](../../../scion/proposal/engine/hypothesis_prompts.py)

pilot 两个主对比均为 2/8 可判、6/8 未知；两个开放层各有 2/2 未知。按已冻结公式将未知按不一致计入规划上界，每层 31 组，两个主对比的规划半宽均为 0.19821。用内存中的演练种子复算 124 个配组、372 个逐行配置，与 pilot 上界一致。A、B、C 各层的开关和 B/C 公开额度与既有配置相符。 [pilot 双评与预算](../../experiments/v0.5/v05-p6-public-pilot-postrun-20261202.md) · [分配和复算入口](../../../tools/p6_mechanism_study.py)

| 资源 | pilot 24 槽实测 | 按 pilot 均值外推至 372 槽，仅供排程 | 31/层的冻结公式上界 |
|---|---:|---:|---:|
| campaign | 24 | 372 | 372 |
| 生成调用 | 1,667 | 约 25,839 | 44,640 |
| 外层进程墙钟 | 7.39 小时 | 114.60 小时 | 465 小时 |
| 正式阶段 | 62 | 961 | 1,488 |
| 公开材料累计 | 0.21 GiB | 3.23 GiB | 310 GiB |
| 全部产物累计 | 0.90 GiB | 13.91 GiB | 待冻结容量与留存量 |
| subject、analysis、checker（各自） | 0、1、0 | 待观察 | 各 14,880 |

公开墙钟和 CPU 上界分别为 260,400 和 171,120 秒。实测可用盘约 54 GiB，310 GiB 是逐行额度求和。正式运行需要逐项核对峰值、只读源副本、评审档案、存储留存策略和账户可承受调用量。pilot 的 token 账只覆盖 18/24 槽。实验负责人依据已冻结的无符号规则和独立评审证据确定 `m`，执行与资源负责人核对调用、时间、存储和可得价格，再把实际结果写入独立预注册。原精度要求或资源约束未满足时保持 `upper_bound_only`，正式 E3 待执行。实测均值只能安排串行时间，已发生的结果与未知保留原评分。 [预算与样本设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#4-预算公开-pilot-与主样本数) · [机器可读成本账](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-draft-20261203/private/readiness.json)

## P6 交付与 P7 提名

1. 正式预注册锁定 E2 独立结果、pilot 与实际模型和运行平台的可比性、每层题池、精确源码与数据、样本数、种子版本、逐行 CLI、分析和双评入口。每个配组的 A/B/C 同题、同起点、同正式配置和预算，独立 fresh campaign。沿用 `formal_target` 与四个正式阶段。使用实际 renderer 和 CLI 复查三臂投影、CVRP 最短可达晋升路径、正式排除及停止处置。双评在表单中先固定实际因果主张的原件定位方式，两份初评和不同段落引文均保存。沿用 P6 的原评分规则。 [P6 正式冻结要求](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#8-设计退出实施与启动证据)
2. 评测侧先接收研究侧的普通 `case_ref`、`origin`、`exposure_kind` 与 `evidence_ref`，覆盖已登记题目、可用源码和工具数据、已执行与披露项。将 `planned_exposure_record_ref` 纳入面板预审后，P7 根据逐行 `handoff` 的计划与实际两份清单做最终核对。预定但未启动的行仍计计划范围，执行记录保持 `not_run`。已启动但缺实际清单，以及已给计划引用但文件无效、丢失或曝光未知时，保留独立性缺口和原 Protocol 结果。评测侧只向研究侧返回覆盖、冲突或未解决项。 [P6 交接实现](../../../tools/p6_mechanism_study.py) · [P7 曝光读取](../../../tools/p7_confirmation_audit.py)
3. 三臂采用同一评测者留存规则。每个分配行保全所用完整起点和实际晋升的终态树，以及候选实际执行树、原生 Verification、Protocol、promotion、终态、配置、成本与曝光引用。原件在清理前保存到 agent 不可见的普通目录。同等接受有完整原生晋升证据而随后资源停止的三臂行。完整结算且无晋升保留 `no_candidate`，缺原件保留 `nomination_incomplete`，当前固定驱动范围外的真实完整树留档为 `driver_unsupported`。 [P7 原生提名核对](../../../tools/p7_confirmation_audit.py) · [P7 实际条件与确认](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md)
4. 每问题在原分配顺序首个正式开放配组预留 A/B/C，共最多六行。比较器始终是受选槽本身的完整起点。预留行未启动或无候选，保留处置并用原行结算额度。其他合格候选记 `not_allocated`。离线演练验证 372 条 `not_run` 交接均保留计划曝光而没有真实曝光，并验证六个预留位置。P7 独立确认预算仍为 1,620 个求解子进程、34,560 秒外墙钟以及零生成调用。实际启动前按候选、比较器与评测侧配置执行原生 `--check`。 [P7 预分配与预算](../../experiments/v0.5/v05-p7-private-confirmation-freeze-20261201.md)

V3 的数据权限、完整源码与科学决策仍由正常执行路径约束。本草案的分配演练、曝光核对和评审属于运行外的评测工作。正式候选的可行性与晋升以原有 Contract、Verification、Protocol 和 Decision 原件为准。 [V3 §4、§8](../../../design/scion-architecture-v3.md) · [Direct runtime addendum](../../../design/scion-architecture-v3-v0.4-direct-runtime-addendum.md) · [离线复算脚本](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-draft-20261203/prepare-readiness.py)

## E2 结束后的曝光更新

补入八槽实际可用、执行和已回读披露的 case，合并后有 916 条来源记录、668 个普通文件路径、145 种原始字节和 127 个归一化 case 键。CVRP 新生成的 40 客户实例实际启动 12 次。Warehouse 开放题中，A/B/C/D 与 A/C/B/D 原始字节不同，但合并到同一个订单集合 case 键，实际分别启动两次和一次，顺序仍保留在各次实验的原件中。另归档 162 项在实际 H 投影中出现的公开原生产物，其中 30 项存在逐字节核对的正文回读，未解析出完整独立 case。 [刷新摘要](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/private/exposure-refresh.json) · [刷新台账](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/private/prior-exposure-refreshed.json) · [产物正文投影与回读](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/private/public-output-delivery-inventory.json)

12 道草案题和其中八个内嵌 case 均未发现字面或受支持归一化形式的冲突。P7 原有 reader 对该台账报告零引用缺口。动态构造、自由文本的部分 case、语义等价重命名，以及实际正式配置的数据闭包由评测侧在冻结前核对。这一轮仍未读取 P7 私有面板。三份刷新产物通过逐字节复算，先前的台账和试点样本计划保留。 [刷新复算入口](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/refresh-exposure.py)

E2 已完成能力准入。P6 正式比较仍需解决试点评分的可判性和资源冻结。15 槽的两份正向初评使用不同原件字节区间，按 pilot 冻结规则保留未知。试点仅有一次公开 analysis，两个开放层的配组仍全部未知。资源表给出原问题及原精度下的保守规划规模，正式启动还需评定同题池、共同生命周期、磁盘峰值、留存和调用量。若需要在较小资源下检验不同的比较或精度，依现有设计单独前瞻定义研究问题和声明范围。 [试点初评差异和样本账](../../experiments/v0.5/v05-p6-public-pilot-postrun-20261202.md#双盲评和原件核对) · [正式启动条件](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#8-设计退出实施与启动证据)

## 6.2 Sol 的运行准备

按 12 月 3 日用户指定的版本，新 P6 方案显式采用 `gpt-6.2-sol`，推理强度沿用 `high`。使用原实验的本地代理执行认证模型目录查询，HTTP 200 列出该 ID，实际生成调用为零。真实生成、上游具体 revision 和计费能力待实际配置核验。既有 `gpt-6.1-sol/high` pilot 留作先前的计量与程序证据。6.2 Sol 的正式分配以其同模型试点的无符号配组结果重新计算，E2 已获支持的原验收仍保留。 [模型目录预检](/home/clawd/research/scion-experiments/v05-p6-formal-preflight-20261203/model-catalog-preflight.json) · [P6 共同运行条件](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#2-任务人口区组和分配)

用实际 CLI 的 mock H 对 12 道正式草案题逐一核对 A/B/C，在 `dbd8998b` 和原试点的 `dd347498` 各执行 36 组首轮渲染。初次逐字节比较识别出现场计量差异。对齐首轮公开操作的墙钟、CPU 和已存字节三项数值后，两版本在每个同题同臂的上下文、系统提示、用户提示和工具 schema 上一致。三臂的公共上下文相同，材料延续仅在 C 初始化。验证和 frozen 实例路径及评审引用未进入首轮投影。使用零生成、零求解和零正式阶段，以上只核验客户端行为。 [36 组配置和 72 次首轮核验](/home/clawd/research/scion-experiments/v05-p6-formal-preflight-20261203/preflight.json) · [离线脚本](/home/clawd/research/scion-experiments/v05-p6-formal-preflight-20261203/preflight.py)

同模型试点沿用原六道公开题、共同 `formal_target`、两档单槽资源和原正式 Protocol。新种子独立抽取四层各两个配组并排列三臂，共 24 个独立槽。集成演练冻结在 `4efb299c`，包含新的语义对账和私有源码工作目录记录，抽样和顺序与初版草案一致。24 条实际 CLI 均通过只到首轮 H 的离线预检，核对了八个配组的共有投影、正式数据排除和完整源码。串行载体另通过 9 项测试，覆盖总时限、账目保留、外置 case 的源码留存、共享故障和草案启动前停止。实际批次于北京时间 12 月 3 日 21:29:44 启动。 [离线验收](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/rehearsal-validation.json) · [实际试点](../../experiments/v0.5/v05-p6-public-pilot-sol62-20261203.md)

旧试点 15 槽的两份支持评级指向同一份 H 响应，4 槽引用区间重叠，11 槽不重叠。抽查 `0005/B` 的两个引文，分别为同一 2-opt 假设中的预测与依据。另一个未知槽 `0001/A` 的两评对证据充分性给出不同评级。新试点先固定普通字节定位，双评独立选取最早合格的实际结论、范围和下一行动。采用 `require_semantic_reconciliation` 后，同一原件区间还要核对为同一条判断。缺对账、不同判断或无法核对时在主分析计 0，敏感性保持未知。当前分析工具通过 80 项相关测试，6.1 Sol 旧试点的双评和样本分析均逐字节复算一致。 [旧试点双评对账](../../experiments/v0.5/v05-p6-public-pilot-postrun-20261202.md#双盲评和原件核对) · [6.2 双评定位说明](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/claim-anchor-guide.md) · [前瞻对账设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#3-主终点与证据规则)

评审打包按原始顺序列出作者响应字段，提供可反查的 UTF-8 区间。遮盖触及正文时只索引字节未变的片段。冻结的初评分别逐字节归档，语义对账另表导入。13 项打包和归档用例通过。对旧 `0005/B` 的选定原件做只读检查时，规范假设区间确实覆盖两份旧引文。该检查未重新评定旧槽。 [打包与归档工具](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/pilot-review-packet.py)

按原公式，全部配组可判且无不一致时，理论下限仍为每层 19 个重复、228 槽、27,360 次生成和 285 小时，累计公开额度为 190 GiB。工作机有约 53.56 GiB 持久盘空间，项目、`/tmp` 和 `/mnt` 共用同一文件系统。仅有一个槽串行运行时，活跃槽的公开额度最多 2 GiB。正式研究还须留存已结算槽的原始材料、非公开 trace 和完整树、盲评包以及临时空间。可行性核对仍需明确长期留存位置、授权调用与墙钟，以及能达到原区间目标的实际样本数。既有 6.1 Sol 的 31/层是旧批未知配组的上界。 [P6 样本与资源公式](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#4-预算公开-pilot-与主样本数)

P7 评测侧已复查两问题各 12 个冻结 case 和 12 个保留 case，覆盖新的 E2 已知曝光、草案题和原冻结证据。两侧固定漏斗的原生 `--check` 通过，在支持的路径、字节和归一化检查中均无冲突及引用缺口。Warehouse 的两种公开订单排列核对为同一个数学 case。正式 P6 的实际任务、访问范围、运行曝光和真实候选仍分别在冻结及执行后核对。 [P7 评测侧汇总](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/private/p7-preflight/aggregate-panel-preflight.json)

评测侧补查了 6.2 Sol 试点冻结源码与输入。24 槽来自六道可用公开题，其中五道实际抽中。与两套独立面板对照了两棵起始树内的 509 个普通文件和 129 个计划 case 引用，在受支持的同路径、原字节和归一化检查中均无冲突及引用缺口。试点的说明型曝光文件继续随其原样保存。正式分配交接逐槽使用实际逐 case 列表，并在结算后另补实测、可用及披露项。 [6.2 评测侧预绑定](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/private/p7-preflight/pilot62-prebinding/aggregate-pilot62-prebind.json)

旧试点三个 Warehouse 晋升链中的候选树均能用原件核对。CVRP 有正式 case 从外置数据根解析，旧指标无法从 case 路径反查两侧实际求解目录。新原始阶段指标仅在评测侧记录两侧实际工作目录，P7 校验工作区、基线版本、同一链中候选的复用及完整源码。原树或已绑定的原生副本不可得时保留提名缺证。150 项双问题离线回归、P7 审计和 Protocol 检查通过，其中两问题的真实 CLI 外层使用脚本化 provider 走正式工程路径。 [P7 源码核对](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md#5-阶段交付与离线验收)

## 正式 P6 与 P7 的启动依赖

同模型试点启动后，用原分配和交接入口对九种样本量做了离线演练。两个主对比的无符号不一致最大总数在 0–8 时，依原半宽规则对应每层 19–35 个配组。用 12 道草案题和临时种子合计检查 2,916 条分配与未运行交接记录。每个规模均能按原规则在两问题首个开放配组分别锁定 A/B/C，形成六个 P7 预留位。核对了组内同起点、正式 Protocol、split、seed 和四阶段额度。实际抽样须在试点双评和预计资源核对后登记。 [复算结果](/home/clawd/research/scion-experiments/v05-p6-formal-sizing-20261203/sizing-and-preallocation.json) · [复算脚本](/home/clawd/research/scion-experiments/v05-p6-formal-sizing-20261203/check-sizing.py)

原规则对应 228–420 槽、27,360–50,400 次生成、285–525 串行小时和累计 190–350 GiB 的公开材料额度。本机持久空间在试点启动前为 53.44 GiB。`/tmp`、`/mnt` 等本地路径共用该卷。正式 P6 冻结时将样本、账户调用额度和实际可留存位置一并核对，计入原始 trace、完整工作区、私有副本、双评包和临时空间。试点每槽产物用于估算排程，完整保存能力按实际冻结资源确定。 [样本及资源上限规则](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#4-预算公开-pilot-与主样本数)

正式 P6 全部行结算后，评测侧按实际曝光与原生晋升链核对预留行。保留原 stage metrics、已评价候选的规范工作区或可核验的原生副本，以及同槽完整起点。合格行在独立面板上先逐候选通过 `--check`，然后执行固定漏斗并保留全部处置。六个预留位置各自结算，既定 P7 上限为 1,620 个求解子进程、9.6 小时及零生成调用。 [P7 面板和预算](../../experiments/v0.5/v05-p7-private-confirmation-freeze-20261201.md)

## 6.2 Sol 试点结算后的资源与曝光

双评原件复核后，B−A、C−B 分别有 2/8 和 3/8 个未知配组，已知不一致均为零。对应保守上界为每层 25 个配组、共 300 槽、36,000 次生成、375 小时、1,200 个正式阶段及累计 250 GiB 公开材料额度。运行主机复核约 51 GiB 可用。正式冻结仍需处理配组未知及长期留存空间，保有完整源码、原始指标和评审记录。 [6.2 双评与样本规划](../../experiments/v0.5/v05-p6-public-pilot-sol62-20261203.md#独立双评与样本规划)

## 正式分配与留存预检

2026 年 12 月 6 日，北京时间。按原双评和样本规则冻结 12 道正式题、四层各 25 个配组及 300 槽顺序。B−A 和 C−B 的规划半宽分别为 0.1890 和 0.1982，均在事先写定的 0.20 内。试点的五处引文差异继续按原判定保留。未知配组只在样本规划中按不一致计入。模型为 `gpt-6.2-sol/high`，运行源码为 `4efb299c192e96c683d791cc8192c777c44afd57`。执行端复算了分配与题池检查，核对了 1,044 个 Git 源文件和 95 个继承运行输入。 [冻结清单](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/freeze.json) · [原生分配](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/assignment.json)

| 正式 P6 资源 | 合计上限 |
|---|---:|
| 物理生成调用 | 36,000 |
| 串行外墙钟 | 1,350,000 秒（375 小时） |
| 正式评价阶段 | 1,200 |
| 公开研究墙钟 / CPU | 210,000 / 138,000 秒 |
| subject / analysis / checker | 各 12,000 次 |
| 累计公开材料 | 268,435,456,000 字节（250 GiB） |
| 外部独立确认 | 0 |

服务器清理了 50 个已过期且没有活动引用的 pytest 临时目录，实测回收约 5.85 GiB。Git 清除 `/tmp/scion-pr1-review` 已失效的工作树登记，对应提交仍在远程跟踪分支。四棵有本地改动的工作树、四棵被实验引用的干净工作树，以及现存实验原件均已保留。主机只有一块 128 GiB 物理盘。清理后根文件系统约有 57 GiB 可用，单是 250 GiB 公开材料的上限即差约 193 GiB。 [现场存储预检](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/operator/storage-preflight-initial.json)

正式部署需要在求解主机上提供持久可写空间。原盘扩容和新卷挂载均可。实际启动前，对同一原件路径核对累计公开材料、私有轨迹与指标、完整工作区及归档副本、盲评副本、临时写入与 P7 输出的可用空间。开始每槽前核对剩余额度与收尾写入空间，持续检查写盘，触及留存下限即停批并结算未运行行。原始轨迹和完整树保留原路径，供字节引文和 P7 读取。试点的平均用量只供调度参考。存储预检、最终 CLI 和数据权限检查、P7 评测侧计划曝光检查及生成入口健康检查在实际路径上完成后，方可启动同一冻结矩阵。 [存储预检工具](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/operator/verify-storage.py) · [P6 启动条件](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#8-设计退出实施与启动证据)

离线演练在普通目录重新装配了 300 条实际 CLI 参数。36 组题目与处理臂使用实际 renderer 和 mock H，核对共同问题上下文、公开开关及 held-out 和评审引用排除。串行载体演练了局部超时继续、共享鉴权故障停批与入口失败零槽启动。双评打包对 300 槽演练了盲号、原件字节引用、双份初评和语义复核。P7 评测侧核对所有计划曝光和 509 个起点文件。两问题的 48 个独立实例均无已记录的路径、字节或受支持归一化冲突，两个漏斗工程预检均返回 `PREPARED`。实际运行曝光与候选仍须在确认前核对。 [离线参数和 renderer 核对](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/operator/offline-render-check.json) · [载体处置演练](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/operator/offline-carrier-check.json) · [P7 计划曝光复核](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/private/canonical-rehearsal-p7-exposure-check.json)

首份离线冻结包含 300 个 `not_run` 行，零次生成和求解。P7 预留 CVRP `block-0001` 和 Warehouse `block-0003` 各三臂，比较器为同槽冻结的完整起点。实际确认仍以原生晋升链与最终曝光审计为输入，合计至多 1,620 个求解子进程、34,560 秒外墙钟、零生成。正式 P6 完成后先归档逐槽状态和独立双评，再用符合条件的正式源码进入 P7。最终验收在独立结果结算后进行。 [初始逐槽处置](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/initial-dispositions.json) · [P7 预分配](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/p7-preallocation.json)

## 当前主机的正式部署

2026 年 12 月 6 日，北京时间。用户要求在当前磁盘可用情况下执行正式 P6。现盘冻结时约有 57 GiB 可用。同模型试点的 24 槽目录实占约 2.15 GiB。以四层三臂的试点均值按样本数扩大，完整归档约为 26.4 GiB。各层各臂采用其两个试点槽中较大值，外推约为 31.7 GiB。两项只用于判断现盘执行的可行性。 [原试点用量](../../experiments/v0.5/v05-p6-public-pilot-sol62-20261203.md#批次终态)

本批在首个真实调用前为这台主机前瞻登记运行存储条件。原设计 §4 以 250 GiB 累计公开额度全额校验留存。本批执行端采用单 runner、原件就地保存、逐配组准入和批级低空间停止。题池、抽签、三臂、每槽资源、正式科学评价与准入、两项对比、盲评规则及 P7 槽位继续采用原冻结。36 组实际 CLI 首轮渲染和 300 槽的评测侧独立面板隔离已在正式路径通过。 [正式运行参数与存储冻结](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/deployment.json) · [正式路径 renderer 核对](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/check-render.json) · [评测侧隔离核对](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/check-p7-planned-exposure.json)

初始磁盘可用空间下限为 18 GiB，其中 8 GiB 供主机和中止写盘，10 GiB 供盲评与 P7。已完成槽按实际待复制文件估算盲评占用，超过初始预留即上调下限。每组开始前另核对三槽完整公开额度与每槽 1 GiB 私有工作余量。组内下一槽和活跃期间继续核对，运行中每五秒检查一次。任何一槽按其原额度写出实际研究材料，已写原件保留绝对路径。达到下限即停止，保留当前槽和全部未运行记录。空余空间是保护条件，整批完成取决于实际产物量。存储停批按未完成正式研究报告，保留可用个案证据及原分母。 [正式串行载体](/home/clawd/research/scion-experiments/v05-p6-formal-freeze-20261205/operator/run-formal.py)

00:29:35，北京时间。正式载体通过模型目录与无生成请求校验，首个 CVRP 开放配组满足 25 GiB 可用空间准入。按原次序启动 `block-0001/B`。最初现场检查在活跃槽确认七份 `gpt-6.2-sol` 成功 H 响应，终态及效果待结算。载体的磁盘拒绝、真实子进程信号收尾、原件复制错误及双评测试共 34 项通过。 [启动时钟](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/execution/batch-clock.json) · [首组存储准入](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/execution/01.storage.json)

## 正式 P6 停批与后续证据

北京时间 2026 年 12 月 7 日 14:32:18，正式 P6 在第 120 槽 `block-0040/A` 按共享鉴权失败规则停批，距首槽约 38 小时 3 分钟。第 120 槽的最后一次 C 研究请求收到 HTTP 401。代理报告单一上游账户被标记为过期、无可用替代，并附上游 503 并发错误。其原生终态为 `PROVIDER_CALL_BLOCKED_INFRA`，载体终态为 `provider_authentication_failure`。可用磁盘为 49.22 GiB，保护线为 18 GiB。停批后本机鉴权、模型目录和请求参数校验通过，代理账面已出现可用账户。该检查调用零次生成，实际生成恢复待核验。 [原始批次终态](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/execution/batch-terminal.json) · [第 120 槽原件](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/execution/120.json)

全部 300 个分配行与原顺序核对一致。120 槽启动，四层各十个配组。33 槽完成并晋升，均为 Warehouse。其余有 58 个无候选、20 个单槽资源停止、7 个局部基础设施失败、1 个局部异常和 1 个共享鉴权失败。180 槽保留 `not_run`。4,540 次真实生成 dispatch 与 4,540 份原始轨迹对账一致，正式评价完成 436 段，已登记的公开材料实占约 1.34 GiB。七个 CVRP 开放槽的同一 frozen 实例在四个种子上两侧同时超时，另一个 CVRP 诊断槽在安全研究历史投影处理 `seed_split` 时异常退出。两类局部故障单独留档。 [逐槽原件](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/execution/results.json) · [终态核对](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/terminal-audit.json)

共享故障触发原 P6 的 `incomplete` 条件。双评覆盖全部分配行，保留先前已有的可核查轨迹与整批分母。后续真实 P6 需要单独登记并核验实际生成能力和既有故障；本批保持封存。P7 的六个预留槽均已启动，CVRP 三臂与 Warehouse A 无候选，Warehouse B/C 各有一棵终态新 champion。先锁定两份 P6 初评，再按原提名树、比较器、实际曝光与固定漏斗核验。候选确认按单个完整 solver 给出局部结论，版本收官仍需原 E3 合同。 [P6 终止规则](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md#6-运行清单故障和原件) · [P7 独立确认](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md)

两棵 Warehouse 树均通过 P7 的原生晋升链与来源核对。每棵终态 champion 和实际 frozen 执行目录的 406 个文件逐字节相同。固定驱动当前对两棵树均报告 `driver_unsupported`。除合法 `vehicle_level` 算子改动，各树还保留了 Scion 自动重写的 `registry.yaml`。原生注册表读入后，六个算子的顺序和配置一致，写出结果也与冻结框架从原起点重新导出的字节一致。固定驱动按磁盘差异逐文件核对 surface，目前拒绝这一额外文件。后续兼容验收须保留实际已评价的两侧完整树，并核验格式等价证明、实际曝光和原独立确认约束。 [六槽提名与驱动核对](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/p7-preliminary-nomination.json)

独立初评盲包已生成并核对 300 个盲号、各类逐槽处置及全部 4,540 条原始轨迹。评测侧另从已启动 120 槽整理实际执行、可用、披露的 case 证据，同时保留未启动槽的计划曝光。独立面板在已取得的路径、字节和可归一化记录中无冲突。部分非晋升工作区已被原流程清理，剩余曝光证明须继续按原生保留件核对，P7 独立性保持待证。 [盲评清单](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/reviews/actual/packet/inventory.json) · [评测侧实际曝光](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/p7-exposure-postrun/aggregate.json)

## 后续正式验证准备

两位独立评审已对全部 300 个分配槽封存初评，未运行处置完整保留。120 个已启动槽中，一评支持 74 槽，二评支持 32 槽，两人同时支持 31 槽。25 槽选中不同的原件区间，6 槽的原件区间与具体判断经盲态语义核对一致。原生审计逐字节通过全部 1,234 处引文。保留两份评分、各槽分歧及全分配分母。原生 `analyze` 将 B−A 和 C−B 都判为 `incomplete`。 [原字节核验](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/reviews/actual/native-review-audit.json) · [原生不完整批次分析](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/reviews/actual/native-incomplete-analysis.json)

北京时间 12 月 7 日 22:41，通过封存运行所用 Scion 客户端、同一本地代理及 `gpt-6.2-sol/high` 发出一次独立的生成探针，3.46 秒返回预期的工具参数。探针使用零试验输入、零重试和零求解，不计入原批次；它确认检查时模型请求可用。对同模型 pilot 的无符号不一致上界重新复算，若把原未运行 60 个配组单独作为新实验，四层各 15 组的 B−A、C−B 同时区间规划半宽分别为 0.2561、0.2686，均高于原定 0.20。沿用现有规划依据，最小规模仍是四层各 25 组，300 槽、36,000 次调用和 375 小时上限。此处确定规划量，新的批次身份、输入和运行条件待前瞻冻结。 [生成探针](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/provider-generation-health.json) · [样本复算](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/sample-recheck.json)

评测侧从原生 `accepted_head` 找回 144 个缺失候选输入的完整文件。剩余 268 个唯一候选输入路径涉及 15 个已清理的 Warehouse 工作区、47 份原始指标。原指标可核对实际求解的分支、阶段、路径及配对基线，工作区数据在实际执行时可写，原源码核对也未包含这些实例字节。已知重叠为零，两条 P7 独立性仍是 `unverified`。后续批次的考核要求是实际传入两侧求解器的普通输入在清理后仍能原样读取，并保留原生路径与阶段的可查关联。 [原生留存恢复](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/p7-exposure-postrun/reconciled-aggregate.json) · [剩余路径复核](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/p7-exposure-postrun/unresolved-endpoint-proof-audit.json)

Warehouse 的 47 个原工作区实例和持久安全根副本逐文件相同。将正式 split 简单改写为绝对路径时，原源码中的 47 个同相对路径副本不再被旧排除逻辑覆盖。P3 已补上显式安全根路径下的源码副本排除，离线复核覆盖了 47 个位置的两类路径。迁移后的 native 配置对两种任务档、两种正式动作共 20 组阶段网格逐一核对，case 顺序、seed 和算法时间额度一致。新的预注册仍须用实际参数核对 H/C 可见闭包以及取用原始字节在清理后的留存。 [旧排除复现](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/warehouse-case-binding-diagnostic.json) · [迁移后排除复验](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/warehouse-case-binding-postfix.json) · [实际网格复验](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/warehouse-absolute-grid-parity.json)

CVRP 七个开放槽共 28 对双侧超时。原基线用原 5 秒算法额度和 15 秒保护量复现两次，同一诊断格重复了两次，其中第二次原计划为健康对照。原档另有同 seed、同额度的成功格。随后单独的栈采样多次定位到 Clarke–Wright 初始构造中的距离或需求节点查找。新源码将线性查找改为惰性节点索引，保留首匹配语义、路线顺序、距离舍入和显式距离矩阵。用同一实例、seed 和预算复核，该格在 4.192 秒返回可行解。这是单格故障复核。另用第 90 槽原 screening 指标离线复现并修复候选阶段标签 `seed_split` 触发 H 历史投影异常的问题。修复保留原始指标并继续执行通用安全校验。原批次继续保留历史结果。 [CVRP 原故障与复现](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/cvrp-blocker-summary.json) · [墙钟诊断栈汇总](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/cvrp-wall-profile/operator-result.json) · [节点索引复核](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/cvrp-patched-node-lookup-probe/result.json)

后续独立 P6 已生成 300 行离线方案，沿用 12 个题、四层各 25 组、三臂运行语义和共同上限。抽签使用新研究标识和独立固定种子，并预览六个同槽 P7 预留位置。原批次已启动的 40 个配组另作评审可判性敏感性核对，只取无符号不一致及未知数。若以该批次的未知率规划，25 组的两项半宽约为 0.218 和 0.216。300 行仍是基于原 pilot 的离线草案，正式冻结须结合预先校准的双评方案、实际 source、case 绑定与总预算。原始评分和已终止批次保持封存。 [独立分配草案](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/separate-formal-300-draft/readiness.json) · [评审可判性敏感性核对](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/reviewer-uncertainty-sensitivity.json)

抽查 12 个盲态分歧案例，在六个支持与否不同的样例中，正向评审均引用原索引漏列的 `research_basis.material_delta`。另六个样例中，一对引用同一响应的不同区间，五对选择相同发现的不同原始动作。后续盲包增加三项已声明的 `research_basis` 正文值，六条抽查缺项均恢复到原字节区间。现有两份初评、语义核对和结论保持封存。两位评审各自对五条与真实题池分离的合成样例使用新定位指引，五条判断与三个正向锚点均一致。该校准仅核对规则可用性。 [盲态分歧诊断](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/reviews/actual/blind-disagreement-diagnostic.json) · [新索引原字节复核](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/review-index-recheck.json) · [合成双评校准](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/review-calibration-result.json)

原正式 P6 的实际占用按四层及三臂逐槽计量。按各单元均值估算，新的 300 槽完整归档约 27.43 GiB，计入原逐组准入和留存保护条件约 44.82 GiB。逐单元采用观测最大值时，两项约 35.52 和 52.45 GiB。复算时磁盘可用 45.78 GiB，首组容量充足，整批均值情景仅有约 0.96 GiB 余量。实际部署按当时可用容量、实际数据布局及明确停批条件复核，以上为经验估算。 [实占与留存复算](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/storage-forecast.json)

P7 固定入口已可在显式登记下复算并接纳两棵提名原树的标准注册表导出；默认拒绝的回归仍通过。两棵树分别以该槽原始比较器通过固定入口 `--check`，各自资源仍为 202 个求解子进程和 4,320 秒。实际独立确认需完成曝光证明与原 P6 双评封存，目前零次确认。 [驱动兼容设计](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md#原生算子注册表的序列化副作用) · [两棵原树的真实入口预检](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/operator/p7-fixed-driver-compatibility.json)

本轮仓库 `not slow` 全量回归 3,327 项通过、1 项跳过。下轮盲包算子工具另通过 24 项合成测试。 [全量回归日志](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/v05-followup-regression.log)

新 300 槽草案已装配到独立离线根。候选框架归档 `cacbe818f6c63f2b5230d6d029f47180b8d78cd7` 的 1,044 个源文件及可执行权限逐项一致。36 组原生 CLI mock H 覆盖 12 题三臂，核对 300 条命令、共同上下文和正式数据排除。另用新源码复验两问题实际阶段 grid 和 Warehouse 的 47 对持久路径及副本排除。离线布局的原生验证消耗零模型调用、零求解、零正式阶段，尚未成为实际运行预注册。 [离线布局](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/offline-layout/offline-readiness.json) · [真实 CLI mock 验证](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/offline-layout/operator/check-render.json)

## 已结算批次的留存整理

北京时间 12 月 8 日清理 11 个无活动进程引用的 pytest 临时目录、旧版 VS Code 远程程序目录及 Go、VSIX 下载缓存，文件系统实测多出 2.47 GiB。原实验和带用户改动或证据引用的工作树仍在。 [现场清理账](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/server-cache-cleanup-20261208.json)

正式 P6 和同模型 pilot 的完整盲评副本按原文件路径可无损恢复。两份冷存分别约为 109 MiB 和 20 MiB。在线保留盲评表、清单、原件映射、独立初评及所有已核引文文件，正式 P6 为 374 个文件，pilot 为 36 个。压缩前后和正式 P6 的全量解包都经过原生双评审计，结论逐项一致。原轨迹、正式 metrics 和原生求解器目录仍以普通文件留存。 [正式 P6 冷存账](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/reviews/actual/retention/compaction.json) · [同模型 pilot 冷存账](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/private/reviews/actual/retention/compaction.json) · [正式 P6 全量还原复算](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/formal-p6-packet-restore-check.json)

正式 P6 的源码留存中，404 个二次副本与同槽原始树逐文件一致，已冷存为约 100 MiB。P7 引用涉及的 20 个槽及其 59 个副本继续在线。120 个 `capture.json` 和全部原生源码工作区保持原路径。切换后的原生 P7 提名复算与切换前一致，404 个目录也已在单独的临时位置完整还原和核对。第一次跨父目录移动只读副本被文件权限拒绝，改用同目录可逆暂存后复验并完成处理。 [源码副本筛选](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/formal-source-copy-candidates.json) · [源码副本冷存账](/home/clawd/research/scion-experiments/v05-p6-formal-sol62-20261206/private/source-retention-archives/compaction.json) · [全量还原核对](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/formal-p6-source-copy-restore-check.json) · [源码副本冷存及还原工具](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/compact-source-copies.py)

留存按作业状态执行。活跃槽沿用准入与磁盘保护线，都保留实际引用。批次终态和两份初评封存、原生字节审计通过后，再运行盲包冷存工具，保留原审计所需的在线副本。需要重新查看完整盲包时用 `--restore-to` 在单独目录还原，审计入口可通过 `--evidence-root` 读取还原后的目录。源码查阅需要冷存副本时，用副本工具的 `restore` 模式生成独立视图。周期巡检可检查可用容量和无活动引用的可复建临时目录，正式原件与仍在运行的工作目录按实际引用保持留存。本次采用结算后压缩。 [盲包冷存及还原工具](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/compact-review-packet.py)

删除还原测试的临时副本后，文件系统从清理前约 45.20 GiB 可用增至 52.96 GiB，净增加 7.76 GiB。以此前 300 槽的高用量经验情景 52.45 GiB 比较，剩余约 0.51 GiB，实际新批次仍按启动时的可用空间检查准入。 [最终容量与维护账](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/operator/storage-maintenance-summary-20261208.json)

6.2 Sol 试点的评测侧账新增 158 条可用、执行和披露记录，其中三条披露经过正文逐字节核对。实际执行、披露的 case 共两个归一化键，均已在计划或历史曝光中登记。12 道正式题草案及其中八个样例仍无已知字面或受支持归一化冲突。P7 实际面板复审继续依据最终正式分配与实际曝光。 [实际曝光汇总](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-refresh-20261203/private/p7-preflight/pilot62-postrun/aggregate-pilot62-postrun-exposure.json)
