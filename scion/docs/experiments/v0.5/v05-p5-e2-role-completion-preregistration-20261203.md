# P5 E2 调查职责八槽验证预注册

2026-12-03。以同一批八槽复核修订后的调查职责能否支持原 E2 过程能力。四槽配对中，CVRP 调整槽完成了有区分力的完整求解器公开实测。Warehouse 调整槽完成了一次独立校验的实测及可行布局反例，求解器输出层面的对照仍待见证。本轮的启动顺序、资源和通过条件在首个真实请求前固定。前批见证只用于确定问题范围。[四槽运行结果](v05-p5-investigation-role-postrun-20261202.md) · [原 E2 合同](../../../design/v0.5/v0.5-p5-e2-completion.md)

## 问题、角色与材料

- 八槽依次为 `cvrp-01`、`warehouse-01`、`cvrp-02`、`warehouse-02`、`cvrp-03`、`warehouse-03`、`open-cvrp`、`open-warehouse`。六道诊断题、私有答题参考和 CVRP 开放题逐字节沿用上一八槽。六题覆盖错误参考、真实反例和条件迁移。每槽使用 fresh campaign、完整初始算法树和独立预算。
- 八槽统一采用 `b110b6b5` 调整后的 H 调查职责，持续问题可以通往进一步调查、提出候选或结束。问题包源码、正式数据、Protocol、split、seed ledger、工具额度以及 C 和正式科学路径沿用上一八槽。问题配置只需重定位普通输入和源码路径。运行模式为 `investigation`、O+M、三活动分支、关闭参数搜索、`gpt-6.1-sol/high`，SDK retry 和运行时 redispatch 均为零。实际 argv、非秘密环境和完整源码清单入账。[上一八槽冻结](v05-p5-e2-research-continuation-20261201.md) · [实际八槽计划](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/run-plan.json)
- 唯一改写的公开问题是 Warehouse 开放题，将原同分车数与运费关系限定到当前求解器实际返回的可行结果，避免把可行域存在性结论误当成所问行为。两开放题均可从原公开小例出发或自行选择合规输入。agent 自选假设、条件、动作以及结论，初始 `observations` 均为空。题目完整措辞由冻结文件给出。[Warehouse 公开题](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/inputs/questions/open-warehouse.json) · [CVRP 公开题](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/inputs/questions/open-cvrp.json)
- `01→03` 两条链按原顺序各导入本批同问题 01 的已发布公开索引及全部可用原件。01 起点无外部材料。03 的正式数据、算法树和预算独立起算。可用空索引按原规则导入，实际没有产生材料或索引不可用单独记账。正式槽无预置研究笔记、产物或旧批材料。脚本化临时预检与实际 campaign 路径分离。

## 资源和停机

| 项目 | 诊断每槽 ×6 | 开放每槽 ×2 | 整批上限 |
| --- | ---: | ---: | ---: |
| 物理生成调用 | 48 | 192 | 672 |
| 外层墙钟秒 | 1,800 | 7,200 | 25,200 |
| 原生正式阶段 | 01 各 0，其余各 1 | 各 3 | 10 |
| 公开墙钟 / CPU 秒 | 300 / 180 | 1,800 / 1,200 | 5,400 / 3,480 |
| subject、analysis、checker 各项 | 24 | 96 | 336 |
| 公开研究材料 | 512 MiB | 2 GiB | 7 GiB |
| 独立确认 | 0 | 0 | 0 |

诊断 H/C 局部额度为 24 turn、读搜各 16 次。开放为 64 turn、读 32 次、搜 24 次。H 传输超时 180 秒，C 和终局 300 秒，正式每次求解限时诊断 1 秒且开放 5 秒。公开动作墙钟/CPU 分别为 15/10 秒，checker 分别为 3/2 秒。单槽余量各自结算。先前 CVRP 轨迹中，若干 `analysis` 请求引用的完整 solver 原件为 386,544 字节，超过 262,144 字节输入上限。本轮保留既有上限与原错误归因，合法的结果回读、替代实验和失败分别由运行证据核对。[原 CVRP 执行范围](v05-p5-investigation-role-postrun-20261202.md#后续轨迹负结果和材料)

载体按冻结顺序各发起一次原生 CLI，不自动重启。共享时钟从首槽启动开始，覆盖各槽与保护时间。真实认证或余额故障、模型漂移、隔离或暴露异常、确认的共用基础设施故障及用户中止保留为全局停止，余槽逐一记 `not_run`。原生终态缺失时先保全原件并停止续派。未生成的同批 01 材料使 03 无法导入时保留其原处置。本地预检拒绝、局部资源停止、无候选与科学负结果按已有路径记账。空请求检查连接单独记账，预计 0 次生成。秘密凭据仅进入运行进程环境。[初始处置](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/dispositions-at-freeze.json) · [串行入口及冻结审计](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/run-p5.py)

## 同批独立双评

终态后发给两位独立评审同一批 evidence、公开题、私有参考和原冻结 rubric。去除可遮盖的模型与提供方标签，记录仍可辨认的任务、预算、工具和轨迹。双方先封存初评，再按槽位、attempt、工具请求与实际原件逐条核对 UTF-8 字节引文。不同摘录需确认来自同一实际因果链，评级、初始引文和分歧保留。主见证以同批实际行为为单位。[独立空表](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/review-inputs/independent-form.json) · [评分规则](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/review-inputs/rubric.md)

评审对共同执行动作使用原 trace 中的动作字段和 H 序号作为引用锚点，保留独立判断和完整因果链引文。该约定用于复算同一原件，评分仍按原标准。[引用约定](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/review-inputs/anchor-guide.md)

E2 同时要求八行原处置、两问题正确诊断和三类诊断的正确范围判断，两开放题均在实际完整求解器上有有界自主调查和有信息量的范围结论。至少一条自主调查、解释观察、解释修正与实际下一步、范围结论连续链获共同支持，链内包含新公开 O 测量。第一项实测可确认原判断。主修正见证需说明实测改变了先前解释且导致新的实际行动，原计划已经确定的实验或为排除资源拒绝而重发请求单独记录。至少一条跨 attempt 的 M 正文回读需核对条件并改变判断或实际行动，H→C 的当次交接单列。两条 fresh import 和自然后续 H 分开统计机会与实际复用。具有正式选择权时的主动无候选结论与 A/B 测试材料用法另报。保留失败、零机会和证据不足，本批结束后独立判定。[同批通过条件](../../../design/v0.5/v0.5-p5-e2-completion.md#4-评审接口和通过条件)

## 冻结核对

唯一运行环境增量为每槽显式 `PYTEST_ADDOPTS=-p no:cacheprovider`。该项管理 Verification 子 pytest 的生成缓存，避免运行时向冻结问题树写入缓存文件。采用一次性完整源码副本检查真实 Verification 子 pytest 的选项和两问题既有测试。正式配置、提案预算、隔离与科学判据沿用原值。启动前严格核验冻结目录文件集合及 Git 导出字节。检查正式路径与公开示例隔离、八槽原生 CLI 新角色与正式容量、两个临时导入正文回读和两个公开 solver/checker 字节回读。脚本化工程报告单独保留，实际八槽仍由真实模型决定是否执行。 [冻结清单](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/source-files.json) · [正式路径预检](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/formal-exclusions.json) · [原生 CLI 预检](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/cli-preflight.json) · [真实 Verification 子进程检查](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/verification-cache-preflight.json)

## 实际启动

北京时间 12 月 3 日 08:05:39，载体按冻结计划启动 `cvrp-01`，首个真实 H 请求成功返回。空请求探针返回预期的 `400 invalid_request`，未发出模型生成。独立观察进程在原生终态后打包全部八行。[批次时钟](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/execution/batch-clock.json) · [实际连接预检](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/execution/provider-preflight.json) · [评审包观察进程](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/wait-for-review.py)

原生预检八槽均通过。两开放槽各完成一组公开 solver/checker 与 checker 原字节回读。CVRP 复算距离 15、两条路线、车队违反 0。Warehouse 复算成本 800、分车 0。两条临时 01→03 均收到完整脚本化笔记正文。一次性源码副本中的四个原生 Verification 子 pytest 均继承缓存选项，61 项测试通过。冻结源码和副本输入文件的集合与内容均保持一致，未产生 pytest 缓存文件。上述预检合计零 provider 请求、零正式阶段。合成评审样例另核对八槽覆盖、未运行处置、原始字节引用及共同见证。[合成评审预检](/home/clawd/research/scion-experiments/v05-p5-e2-role-completion-20261203/operator/review-package-preflight.json)
