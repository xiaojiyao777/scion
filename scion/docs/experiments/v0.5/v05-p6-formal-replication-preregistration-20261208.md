# P6 独立正式对照预注册

*2026-12-08 · 北京时间 · 研究标识 `v05-p6-formal-replication-plan-20261207`*

**后补终态**　12 月 10 日 09:48:47 因存储保护线停批。222 槽已启动、78 槽未运行，E3 不完整。[终态与后续方案](v05-p6-replication-postrun-20261212.md)单列，以下保留原始预注册与启动记录。

本批完成 P6 原有两个对照。B−A 衡量当前会话的公开观察与材料，C−B 衡量进一步开放跨 attempt 材料。沿用 CVRP 与 Warehouse 的诊断和开放问题，共 12 个正式任务。四层各 25 个配组，每组随机分配三臂顺序，全部 300 槽从各自完整起点和空研究状态启动。12 月 7 日因代理鉴权停止的原正式批次保留 120 个已启动槽和 180 个未运行槽，仍按原双评报告为不完整。新批次使用独立抽签和输出，独立估计效果。 [P6 设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md) · [原批次终态与双评](../../planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#正式-p6-停批与后续证据)

## 样本量、预算与停止规则

原规则只用同模型 pilot 的无符号配组不一致，规划上界将未知按一次不一致计。每层 25 组的两项规划半宽分别为 0.1890 和 0.1982。每层 24 组时 C−B 为 0.2029。原停批前缀的双评敏感性约为 0.218 和 0.216，提示实际精度可能超出目标。按既定规则报告实际区间、分歧与任务聚类敏感性，样本量冻结后维持原分母。 [同模型 pilot 复算](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/sample-recheck.json) · [历史前缀敏感性](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/reviewer-uncertainty-sensitivity.json)

共同上限为 36,000 次真实生成调用、375 小时串行外层墙钟和 1,200 段正式评价。单槽按任务档分别使用 48 次／1,800 秒或 192 次／7,200 秒，最多四个正式阶段。SDK 与 Scion 重试均为零。单槽无候选、局部资源耗尽和普通局部故障按原顺序继续。真实鉴权或配额失败、确认的共享基础设施或模型漂移、隔离破坏、留存或磁盘故障以及人工中止按冻结策略停止，逐槽保留已运行、失败和未运行原件。 [完整分配](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/assignment.json) · [停止规则](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/stop-policy.json)

沿用当前主机的串行存储准入。以 18 GiB 可用空间为基本保护线，包含 8 GiB 主机与收尾空间、10 GiB 双评与 P7 空间，随盲包估算上调。每组三槽开始前核对完整公开额度加各槽 1 GiB 私有余量，运行期间继续检查可用块与 inode。历史高用量情景约需 52.45 GiB 可用，启动时实际余量见部署记录。250 GiB 是全部公开单槽限额相加，运行以每槽原限额、实际占用和停机保护入账。原始证据就地保存，已结算的冗余副本可按既定核验方法冷存。 [历史容量复算](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/storage-forecast.json) · [部署记录](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/deployment.json)

## 原件、双评与 P7

真实 CLI 使用 `cacbe818f6c63f2b5230d6d029f47180b8d78cd7` 的完整运行时源文件与 `gpt-6.2-sol/high`，通过原本地代理生成。两问题正式 case 绑定持久只读路径，源码副本与正式 case 按现有隔离规则排除。复核阶段网格、正式时限、实例字节与所有 300 条命令，36 种任务与臂的首轮投影走真实 CLI mock。 [科学输入冻结](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/freeze.json) · [阶段网格](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/grid-and-alias-audit.json) · [首轮投影](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/check-render.json)

两位评审以新盲号独立登记最早合格的判断、事实条件和实际下一步，先锁定两份初评，再复核共同原件字节和语义。主分析使用一致判断；原件不足、分歧和未运行保留在全分配分母及未知敏感性中。新版定位覆盖三项 `research_basis` 证据。五个独立合成样例验证了取证流程，实际一致率由新批次记录。 [双评政策](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/review-policy.json) · [双评校准](/home/clawd/research/scion-experiments/v05-p6-next-preflight-20261207/review-calibration-result.json)

P7 仍只预留每个问题第一个开放组的 A/B/C，共六个位置。仅可用该槽终态正式晋升的完整树与原槽完整起点作配对，最多 1,620 个求解子进程、34,560 秒外层墙钟。已知历史和计划曝光由评测侧核对。原批次尚有 268 条历史实际实例路径不可核验，两条旧提名的独立性继续待证。新批次还需终态实际曝光、精确源码、独立面板和双评封存核对，随后才有独立确认。 [P7 预分配](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/p7-preallocation.json) · [独立确认设计](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md)

## 启动与现场核验

操作端通过 9 项离线载体测试。第一次正式路径预检将 Warehouse 的空 canary 覆盖误判为缺项。按原入口语义复核，实际从 split 读取三个冻结实例。修正核验后通过预检，正式配置及预算继续使用同一冻结值。评测侧复算新批 300 槽的计划曝光与两套既有独立面板，已知记录无冲突。历史缺证单列。 [载体预检](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/carrier-offline-preflight.json) · [评测侧计划曝光](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/private/check-p7-planned-exposure.json)

北京时间 00:35:24，串行载体启动。模型目录和客户端路由检查通过，首组可用 52.92 GiB，准入需 22 GiB。00:35:48 首槽 Warehouse 诊断 `block-0001/C` 已有六次成功的 `gpt-6.2-sol` 响应。批次在运行，完整对照结果与 P7 确认待终态。 [运行时钟](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/batch-clock.json) · [首组准入](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/01.storage.json)

北京时间 00:46:16，首槽结算为 `no_candidate`，成功响应与物理调用均为 38 次，完成四段正式评价且无晋升。44 条正式实例的两侧路径记录均与持久数据一致，源码留存完成。A 槽按原顺序启动，截至 00:47:31 已收到 11 次成功响应，批次继续运行。 [首槽终态](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/01.json) · [首槽源码留存](/home/clawd/research/scion-experiments/v05-p6-formal-replication-sol62-20261208/operator/execution/01.source.json)
