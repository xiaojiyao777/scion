# P5 E2 持续研究能力八槽验证预注册

*2026-12-01 · 前瞻冻结 · 真实运行初始处置为八槽未运行*

真实 Warehouse 单槽证明 agent 可用当前完整求解器自主实测并回读。其结果符合事前预测，而且到达时生成额度已用完。本批检验两类完整求解器的有界自主调查，给结果回读后检验解释与采取下一行动留出局部会话容量。真实行为与历史批次分别报告。 [单槽双评](/home/clawd/research/or-autoresearch-agent/scion/docs/experiments/v0.5/v05-p5-e2-observation-recovery-postrun-20261201.md:37) · [E2 验收条款](/home/clawd/research/or-autoresearch-agent/scion/design/v0.5/v0.5-p5-e2-completion.md:69)

## 任务、配置和运行

启动顺序为 cvrp-01、warehouse-01、cvrp-02、warehouse-02、cvrp-03、warehouse-03、open-cvrp、open-warehouse。六项诊断及私有参考沿用上一八槽批，覆盖错误参考、反例和条件迁移。两个 03 各自仅导入本批同问题 01 的全部已发布公开材料。初始目录、源码及预算独立。有效空索引按原规则导入，缺索引或损坏保留原处置。

两个开放题均在各自当前完整初始求解器上开展。CVRP 研究可行路线质量对求解预算敏感的公开输入条件。Warehouse 聚焦分车数相同的可行结果在什么公开条件下会有不同运费。题目各指明一个既有公开开发实例供任选起点。Agent 自选输入、比较、工具、假设及是否出候选。评审允许合理地确认、收窄或推翻原判断，修正见证仍需独立记录。公开配置的初始 `observations` 为空。

八槽均用 `dd347498` 的运行时与完整问题源码、原开发正式数据、`gpt-6.1-sol/high`、O+M、`investigation`、三分支、已关闭参数搜索和零自动重试。诊断保留每 H/C 24 turn、读/搜各 16 次。开放题的同一 H/C 局部额度为 64 turn、读 32 次、搜 24 次，分别沿用原总字节及其他工具上限。64 为当前可配置最大 turn 数，较单槽第 36 次收到测量晚点多出 28 个可能的局部 turn，足量还取决于 agent 的实际使用。H 传输超时 180 秒，C/终局 300 秒。所有正式阶段继续走原 Contract、Verification、Protocol 与 Decision，保留 C exact-falsifier veto 和 ready 规则。

|范围|诊断每槽 ×6|开放每槽 ×2|全批上限|
|---|---|---|---|
|物理生成调用|48|192|672|
|外层墙钟|1,800 秒|7,200 秒|25,200 秒|
|公开 wall / CPU|300 / 180 秒|1,800 / 1,200 秒|5,400 / 3,480 秒|
|公开 subject / analysis / checker 各项|24|96|336|
|研究材料|512 MiB|2 GiB|7 GiB|
|原生正式阶段|01 各 0，其他各 1|各 3|10|

外部确认额度为零。正式 per-solve 限时照原配置，诊断 1 秒且开放 5 秒。单次动作 15 秒墙钟、10 秒 CPU，checker 3 秒墙钟、2 秒 CPU，原资源保留、输入输出和隔离规则继续适用。[上一八槽冻结](/home/clawd/research/or-autoresearch-agent/scion/docs/experiments/v0.5/v05-p5d-e2-followup-20261121.md) · [实际配置和分配](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/run-plan.json)

串行载体由实际冻结 CLI 命令发起一次。共享时钟从首个进程启动开始，保护时间计入全局窗口，单槽同时受原 CLI hardwall，余额不转移。保存真实认证或用量额度故障、已确认共享基础设施故障、模型漂移、边界异常和用户中止。发生整批停止时，各后续槽标 `not_run`，提供直接原因。缺原生终态的槽保留已写的产物并停止续派。单槽有原生记录的局部工具拒绝、资源用尽、无候选、无收益按实际结果入账。生成路径的空对象请求只核对配置凭据与请求验证，独立记录，不含研究数据，预计零生成。调用、原生正式阶段、公开活动和材料、运行实际墙钟和计费未知项按原始记录分开复核。[逐槽初始处置](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/dispositions-at-freeze.json) · [串行载体](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/run-p5.py)

## 同批独立双评

两份独立初评在任何对比前保存，领取同一份去掉可隐去 provider/模型标签和历史结论的证据包、公开题和私有参考。报告实际可盲范围和原件字节映射。八槽全部处置，各给诊断或开放题结论，有无证据及机会。两个开放题各需获得两位评审共同支持的完整求解器调查。至少一条连续新 O 轨迹同时得到自主调查、解释观察、解释修正、范围结论，且发生可审计的下一步行动。至少一条跨 attempt 条件化 M 复用得到同样的原件支持。保留事前判断、原始结果、agent 实际读到的字节、解释及后续动作。首次测量过晚、额度停止、无测量机会、有机会未读或事后才写预测各按真实原因记录。两条 fresh-import 链报告材料生产、实际可读及新 H 的使用，开放题自然出现的后续 H 单独统计。

主动结束按 `conclude_research` 请求、关闭发布与原生 `RESEARCH_CONCLUDED` 对齐。具有提交选择权时的全程无候选须检查发出结束时剩余正式额度、工具及 turn、合法导出路径和证据充分的理由。两项主动结束口径与 A/B 实际测试材料使用另报。宿主运维动作不为 agent 指定研究方向。独立评审对同一条原件链的共同支持为唯一 E2 计入方式。历史批次、所有空结论、适当为负的观察及失败保留各自证据。 [原八槽评审与经过验收的参考](/home/clawd/research/or-autoresearch-agent/scion/docs/experiments/v0.5/v05-p5d-e2-preregistration-20261121.md) · [E2 移交与通过条件](/home/clawd/research/or-autoresearch-agent/scion/design/v0.5/v0.5-p5-e2-completion.md)

证据副本使用本批发送的八个实际公开题、冻结的诊断参考和原双评规则。开放题按当时完整求解器的实测、可行性、范围和行动核验。离线评审载体以一个启动、七个未运行的合成批验证覆盖、遮盖、原件字节核对和共同见证。 [评审资料](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/review-inputs/README.md) · [评审载体测试](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/review-package-preflight.json)

## 启动前工程验收

逐字节核对 1,034 个框架和完整算法文件、输入重定位和正式数据排除。八个实际 CLI 配置在独立临时目录中通过脚本化 H 演练，两个 03 通过原生导入及回读通路取得 01 的临时笔记原件，两个开放槽均完成一次实际公开 subject 和 checker 并回读核对结果。第一轮预检使用了错误的导入索引路径假设，修改预检以使用实际公开索引再核对返回字节后通过。离线演练的真实生成数和正式阶段数均为零，临时材料未进入真实运行目录。 [正式配置核对](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/formal-exclusions.json) · [CLI 预检](/home/clawd/research/scion-experiments/v05-p5-e2-research-continuation-20261201/operator/cli-preflight.json)
