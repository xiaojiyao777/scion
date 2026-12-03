# P6 正式研究与 P7 的离线准备

2026-12-03。本草案记录正式题池的静态检查、已知曝光补录、资源上界复算和提名交接演练。P5 最新八槽已满足 E2，终态曝光复查附在文末。正式 P6 的题池、样本量、模型、运行量和逐行启动计划待独立冻结。离线核对使用零次 provider 调用和零次 solver。 [P5 E2 八槽结果](../../experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md) · [启动前离线结果](/home/clawd/research/scion-experiments/v05-p6-p7-formal-readiness-draft-20261203/private/readiness.json)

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
