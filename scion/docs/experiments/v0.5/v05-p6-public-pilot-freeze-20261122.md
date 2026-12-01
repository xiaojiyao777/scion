# P6 公开 pilot 条件冻结

2026-11-22。预先登记六道题、八个配组及 24 个 fresh campaign，固定源码、调用参数、预算、停机条件和独立双评。当前冻结版采用完成观察入口修复的 `dd347498`。用户于 2026-12-01 授权执行真实 pilot。 [冻结计划](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/run-plan.json) · [P6 对照设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md)

## 版本与配置

|项目|当前冻结|
|---|---|
|框架与算法|普通文件快照由 `dd347498` 的 `scion/scion`、`scion/tools`、固定复验入口与完整 `surrogate` 导出，共 1,046 个文件。CVRP 和 Warehouse 的两棵完整起始树逐文件和 P5d 后续批的起始树比较，内容一致。三臂使用同一个快照。|
|初始问题与随机分配|四个诊断题与两个开放题，共四层。题面逐字节匹配已有公开题，`observations` 空。每层两次有放回抽样，固定任务、分配、分析种子 `2026112201/2026112202/2026112203`。题目、分层、每组 A/B/C 次序及预算与草案一致。|
|A/B/C|A 用缺省 O/M 均关闭，B 开 O 关 M，C 开 O/M。H/C 局部资源文件与组内题面、完整初始算法、正式 Protocol、案例和 seed 完全一致。B/C 使用同一套观察资源和修复后的资源说明。|
|运行|每槽从空的独立输出根启动实际 CLI，`formal_target`、`--rounds 4`、原默认三分支。逐槽 argv 和工作目录写入冻结清单，无指定研究面、改动文件或科学动作。|
|模型与环境|本地 OpenAI 兼容代理、`gpt-6.1-sol`、`high`，SDK 自动重试和 Scion redispatch 均为 0。H、C turn、C finalize 请求时限分别为 180、300、300 秒。求解相关线程设置为 1，解释器和库版本入清单。后端实际 revision、价格和未披露的上游行为保持未知。|
|正式数据与权限|两题从 P5d 后续批复制各自正式 split、seed、数据及 diagnostic/open Protocol。只重定向副本根路径。正式配置及私有评审材料保持 host-only，公开 fixture 及安全源码投影由原问题包提供。|

先前 `87414f0d` 的冻结原件保留。其后的 O 入口修复触及 B/C 实际能收到的资源约束与反馈，所以另行冻结完整新快照并重新验收精确配置。前版、旧草案与已有 E2 数据均不纳入 24 个 pilot 槽位。 [六题登记与 24 行分配](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/assignment.json) · [前版冻结计划](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r1/run-plan.json) · [E2 交接](/home/clawd/research/or-autoresearch-agent/scion/docs/experiments/v0.5/v05-p5-e2-open-diagnosis-postrun-20261122.md)

## 预算与停止

|资源|诊断槽|开放槽|整批|
|---|---:|---:|---:|
|物理生成调用|48|192|2,880|
|外层墙钟秒|1,800|7,200|108,000|
|正式阶段|4|4|96|
|正式单侧求解秒|1|5|逐原生阶段计账|
|B/C 的 subject、analysis、checker 启动上限|各 24|各 96|各 960|
|B/C 的公开 wall / CPU 秒|300 / 180|1,800 / 1,200|16,800 / 11,040|
|B/C 的材料存储|512 MiB|2 GiB|20 GiB|
|外部独立确认|0|0|0|

严格按分配表串行。整批单调时钟自首槽启动计 108,000 秒，实际当前槽同时受其 CLI hardwall 和批次剩余时间约束。正式计数以原生已完成阶段为准。局部拒绝、单槽资源终止及无候选保留并继续下一个计划槽。真实认证、用量额度、确认的共享基础设施故障、模型策略漂移、隔离或曝光违规、用户中断及总资源上限触发停批。余槽按原顺序逐行保留 `not_run` 和直接原因。每槽保留已有输出、原生终态与 Decision、独立计时及计费未知原因。不补跑、不换任务或 seed、不转移额度。认证探针独立计账，密钥只在获准启动时由执行环境提供。 [冻结停止规则](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/stop-policy.json) · [冻结时 24 条处置](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/dispositions-at-freeze.json)

## 离线检查与双评

12 月 1 日补齐了 r2 的串行执行载体，按冻结顺序透传 24 条原生 CLI argv。七项离线测试核对共同时钟和调用计数、单槽资源停止后的续跑、共享故障停批及余槽处置，以及保留可核验的原始工件。冻结源码中的 1,044 个受版本管理文件与 `dd347498` 逐字节相同，冻结目录另外包含两个预检生成的工具字节码缓存。该次预检未调用真实 provider，未创建实际 campaign。 [串行载体](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/run-pilot.py) · [载体验收记录](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/carrier-preflight-20261201.json)

24 槽逐一通过原 CLI 和问题适配器预检。每槽在临时输出根由脚本化 H 获取首个投影，再发出预定的工程停止。组内共同 H 字段、精确公开问题、A/B/C 可见差异及后续正式案例路径和私有参考的排除均已核对。两题各档的 B/C 完成八组公开 subject 与独立 checker，结果进入下一次脚本化 H 的输入。逐个正式案例用原分辨器核对路径及字节，且公开 fixture 无同路径或同字节冲突。CVRP 的最短晋升路径需初筛、扩样、验证、frozen 四段，配对数为 20、48、24、48。Warehouse 存在三段最短路径，若要求初筛或验证扩样，多用一段。筛选扩样会重复部分 case，按正式执行量计账。 [逐槽预检](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/preflight.json) · [资料投影与正式网格](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/visibility-and-stage-plan.json)

两位评审从彼此独立的会话接收同一脱标签原件包和冻结参考。私有映射已固定 24 个盲槽及展示顺序。允许依据原迹核验最早符合标准的判断，零收益、放弃或限定范围的结论都有同等证据要求。两份初评各自锁定，之后通过原件字节对照及同一判断核验。臂、运行顺序、模型与其他评审的标签遮蔽，工具与预算仍可能透露臂。缺初评、原件或实际后续 H 机会须保留，未运行没有实测评分。 [评审口径与盲表](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/review-policy.json) · [数据曝光记录](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/private/exposure.json)

E2 逐槽交接已记录八槽后续批、四槽诊断和 Warehouse 单槽的原件、机会、计账及独立双评。首批认证失败与七条未运行另行保留。所有结论按各自预注册范围交接，E2 仍待验收。 [逐槽交接](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/e2-row-handoff-20261201.json)

空运行台账通过原 `pilot` 分析入口，24 行均保留为未开始，规划数据全部保持未知。正式 P6 矩阵依赖真实 pilot 原件、无符号不一致数和原 E2 证据判据。P7 独立确认使用另外冻结的合格提名和未暴露人口。此次离线冻结派发真实生成 0 次、执行正式阶段 0 个、启动独立确认 0 次。 [空台账分析检查](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/no-start-planning-check.json)

## 12 月 1 日运行交接

P6 的持久进程已进入等待。P5 新八槽全部有原生处置、批次未因全局故障终止且 P5 本机进程退出后，载体执行冻结的 P6 命令。等待期间不发探针或真实调用。P5 的局部无候选和局部失败保留原处置。全局或无法判明的异常停止后由运行者核对，保留 P6 未运行记录。试点预算从其首个槽位启动计时。两份独立评分归档及原件映射已通过 24 行未运行及单行真实格式的合成演练，产生实测结果后按原双评标准处理。 [P5 前瞻预注册](v05-p5-e2-research-continuation-20261201.md) · [P6 启动等待记录](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/operator/p5-handoff-wait-start-20261201.json)
