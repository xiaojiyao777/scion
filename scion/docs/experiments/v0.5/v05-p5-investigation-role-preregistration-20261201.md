# P5 调查职责配对试验预注册

2026-12-01。两个开放问题各做一个配对，共四个 fresh campaign。主要比较 agent 能否在首次正式 H 导出或主动结束前，自主完成一次有区分力的完整 solver 测量。只改变 `investigation` 模式 H 的两段职责文字。P6 公开 pilot 结束且进程退出后才可串行启动。本批在冻结时四槽均未运行。[调查职责设计](../../../design/v0.5/v0.5-p5-investigation-role-design.md) · [前一批开放题证据](v05-p5-e2-research-continuation-postrun-20261201.md) · [实际运行配置](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/run-plan.json)

## 配对及资源

控制臂使用 `1e23f6be`，调整臂使用 `b110b6b5`。两个框架快照各有 1,034 个普通文件。两个 H 渲染器和一个离线测试文件不同，其余文件逐字节相同。两臂分别从实际冻结的框架目录导入，问题内共用同一个完整初始 solver、实际数据根和配置路径。运行目录与候选、结论、历史材料各自 fresh。试验封存完整源码与日志，候选产生后由各槽继续沿原生科学链研究。

两道题的正文、空初始观察、公开开发实例、问题 YAML、正式 split、seed ledger、Protocol 与模型配置来自前一批的对应开放槽。仅为输入目录和初始算法树更新本机普通路径。O 与 M 均开启，`investigation` 允许主动结束或在既有权限内导出 H。前一批的模型、采样策略和传输上限继续使用 `gpt-6.1-sol/high`，不设置温度或 top-p。按物理生成请求计费，SDK retry 与 Scion redispatch 均为零。三活动分支与关闭参数搜索保持既有配置。

由固定种子 `20261201` 先排列问题，再随机选择第一对的臂顺序。第二对反转臂顺序，使两个条件各有一次先跑。实际顺序为 Warehouse 调整、Warehouse 控制、CVRP 控制、CVRP 调整。每槽 H/C 局部 64 次 turn、32 次读和 24 次搜，其余工具、字节、内存、进程与隔离额度沿用开放槽。单次公开动作墙钟 15 秒、CPU 10 秒，独立 checker 为 3 秒和 2 秒。正式 per-solve 限时 5 秒，槽内外墙钟包括启动、研究、正式评价及终止保护时间。不得转移槽位剩余额度。

| 项目 | 每槽上限 | 四槽总上限 |
| --- | ---: | ---: |
| 物理生成调用 | 192 | 768 |
| 串行外层墙钟 | 7,200 秒 | 28,800 秒 |
| 正式阶段 | 3 | 12 |
| 公开墙钟 / CPU | 1,800 / 1,200 秒 | 7,200 / 4,800 秒 |
| 公开 subject、analysis、checker 各项 | 96 | 384 |
| 公开研究材料 | 2 GiB | 8 GiB |
| 外部确认 | 0 | 0 |

## 主见证与独立双评

评审在所有四槽处置就绪后，从相同证据副本开始各自初评。副本按随机盲槽标签排序，隐藏原运行顺序、臂、模型及两层首段职责文字。保留研究题、工具、预算、执行原件及槽内回复因果顺序。首段等长遮盖保留原件字节坐标。绝对时间、原运行位置和原件映射存于评审副本之外。评审可能由遮盖长度、模型自述及资源或反馈模式推测条件，需报告实际可盲范围。引文只用副本中未被遮盖的字节。两份评审分别保存原版、引文核对和任何引文修订后才揭晓分配。打包入口已用两个已开始、两个未开始的合成槽检查终态门槛、盲槽排序和原件引文。[独立评审记录表](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/review-record-template.json) · [评审包入口](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/prepare-review.py) · [合成预检](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/review-package-preflight.json)

每槽主窗口从首次 H 到首次正式 H 导出、接纳主动结束或资源或故障终态。两评审都需定位同一个由 agent 自主提出的观察、实测前可核对的两个解释或有区分力的判断、相应公开输入与望见的结果差异。以完整 solver 的实际结束、独立 checker、可行性和目标核对作为完成证据。主指标为窗口内至少一个合格的共享见证。若出现多个候选见证，以原始顺序最先满足全部条件的共享见证为主，同时保存后续轨迹和分歧。一个分析脚本、一条请求、被拒预检、单独的 checker 或正式 Protocol 筛选分别保留各自意义。

逐槽记录 `witnessed`、`not_witnessed`、`insufficient` 或 `not_run`。在完整且可追溯的资源窗口内未见合格测量，记 `not_witnessed`，附上资源截止或主动结束的直接原因。证据不足、未知结果及共享运维中断不可替代为失败。双评对测量是否成立或原件归属有分歧时，保留原判并先核对原件。没有同一可核查证据链的正面评分不计主见证。

两份初评完成后，对账逐条核验原始字节、槽位范围和共同见证。正面主见证需指向同一个 H 观察请求及同一次完整 solver 和独立 checker 的原件。对账脚本使用合成四槽验证可比较、不可比较及跨槽或非观察引文拒绝。[双评原件对账](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/compare-reviews.py)

逐问题公布配对结果和原始分母。两臂的真实额外资源、缓存、provider 用时和后续行为单列。辅助指标包括首次可核查的结果回读、解释确认或修正、修正后可审计的下一步、跨 attempt 条件化材料使用及有正式选择权的主动结束。只有两臂都可评时才给方向，调整独有、控制独有及一致结果分别保留。每问题仅一对，观察到的改变仅说明这两题和本次预算里的走势。完整 E2 仍走原同批八槽条件，正式 P6 与 P7 各沿其已声明的准入和独立证据路径。[E2 验收合同](../../../design/v0.5/v0.5-p5-e2-completion.md)

## 停机、保全与离线验证

沿用上一轮的串行载体，四槽分别执行一次冻结的原生 CLI。物理生成上限和单槽外墙钟同时生效，批次时钟从首槽启动计 28,800 秒。运营者在生成请求前核对配置连接，使用空对象请求单列凭据和请求验证，预计零生成。真实认证、用量余额、共享基础设施不可用、确认的模型漂移、隔离或暴露异常、用户中止均触发批次停止。若某槽不能提供原生终局证据，先保全现有材料、终止续派，新槽按原计划记 `not_run`。局部资源停止、有效无候选、科学负结果都保留实际消耗与轨迹，其他计划槽按原顺序继续。原始终态、逐槽 CLI、按序 trace、可见材料、阶段产物、候选来源、outer 用量及未知货币成本均保留，首个真实错误仍留原件。[串行载体入口](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/study.py) · [初始处置](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/dispositions-at-freeze.json)

通过固定时钟的原生 CLI 脚本检查四槽，实际命中各臂导入路径。比较交给 provider caller 的结构、两层职责文字之外的文本、缓存块、工具 schema、可用动作及请求限制。脚本按原 `conclude_research` 路径完成，零 provider、零 solver、零正式阶段。前一批目录新增八项 `.pytest_cache` 文件，其已冻结的 1,034 个普通文件逐字节匹配控制代码。两臂新快照都直接从声明的 Git revision 导出，未复制缓存。正式数据的解析和排除另用上一轮的静态检查复核。P6 正常完成 24 槽并退出后，另串行执行四槽脚本化真实 subject/checker 和 checker 字节回读，保留独立工程验证结果，再进入真实评估。[CLI 投影检查](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/cli-preflight.json) · [正式数据排除](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/formal-exclusions.json) · [双问题脚本入口](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/preflight.py)

串行接续进程已排队。它确认 P6 完整终态和载体退出，依次执行五项定时生命周期测试、四槽原生检查和冻结的真实研究。全局停批、终态缺失及验证失败保存在接续账中，仍未派发的槽位沿用初始处置。等待期间没有 P5 探针或模型调用。独立观察进程将在原生批次终态后生成盲评证据包。[接续启动记录](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/serial-handoff-start.json) · [证据包观察进程](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/wait-for-role-review.py)

## 12 月 2 日首次接续阻塞与恢复

P6 的 24 槽结束后，P5 首次接续通过了全部五项定时测试。正式链内启动的子 pytest 各在调整臂源码根和 `surrogate` 根生成 `.pytest_cache`。外层 pytest 命令禁用了自己的缓存，子进程仍使用自己的 pytest 参数。额外八个文件触发严格文件清单校验，首次接续在 solver/checker 预检前停止。真实四槽均未派发。[首次接续终态](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/serial-handoff-failure.json) · [首次预检日志](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/solver_checker_preflight.log)

逐字节核对两臂各 1,034 个原冻结文件，均无缺失或改动。仅将两个生成的缓存目录移入恢复留档。重新运行原文件清单审计，四槽各完成一组脚本化真实 solver、独立 checker 和 checker 字节回读。Warehouse 两臂均复算成本 800、分车 0。CVRP 两臂均复算距离 15、两条路线、车队违反 0。四次检查合计零 provider 和零正式阶段。[生成缓存及原接续脚本](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/handoff-recovery-20261202) · [四槽回读预检](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/solver-readback-preflight.json)

恢复载体在一次性源码副本里执行五项定时测试，再复查冻结源码。真实运行经过原启动入口校验四槽回读报告和原 P6 完整终态。恢复阶段使用独立日志和观察进程，原失败记录及已冻结源码、模型、分配、预算和判据全部保留。[恢复启动记录](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/serial-handoff-start-recovery-20261202.json)

副本中的五项定时测试全部通过，耗时 140.52 秒。随后冻结源码、输入与四槽命令复查通过。北京时间 07:59:27，真实首槽 `slot-01` 启动，首个 H 生成请求成功。批次从原定首槽开始计入原预算，观察进程等待原生终态后打包。[定时测试日志](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/timed_lifecycle_tests-recovery-20261202.log) · [冻结复查](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/frozen_source_audit-recovery-20261202.log) · [真实批次时钟](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/operator/execution/batch-clock.json) · [首个真实请求](/home/clawd/research/scion-experiments/v05-p5-investigation-role-20261201/runs/slot-01/llm_traces/20261201T235932356082_hypothesis_research_turn_5ac97241.json)
