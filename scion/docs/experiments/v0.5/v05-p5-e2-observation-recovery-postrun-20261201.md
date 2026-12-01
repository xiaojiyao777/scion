# Warehouse 单槽观察验证结果

2026-12-01。真实 agent 自主构造输入，发起一次公开实测，随后回读完整求解器结果。独立 checker 复核通过。两位评审一致认定结果支持了实测前的解释，未出现解释修正及由此改变的行动。**单槽证明自主实测和结果回读可走通，完整 E2 仍待验收。** [冻结方案](../../../design/v0.5/v0.5-p5-e2-observation-recovery-verification.md) · [双评对照](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/operator/review-20261201/comparison.json)

## 实际执行

原计划的唯一 Warehouse 槽从 `dd347498` 的完整框架快照启动，使用冻结的完整 solver、题目、正式输入、模型和资源配置。启动前逐字节核对了 628 个框架文件及 406 个求解器文件。本机模型目录确认冻结别名可用，预检使用 0 次生成。运行未改题、重试、导入以前的材料或增加槽位。 [实际启动记录](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/operator/real-20261201/launch.json)

|项目|结果|
|---|---|
|生成|36 / 36 次实际调用，36 份 trace，36 次成功返回|
|进程墙钟|142.185 / 1,200 秒|
|公开执行|1 次 subject、1 次 checker、0 次 analysis|
|公开资源|最新 session 记录墙钟 2.091 秒、CPU 2.081 秒。退出时材料目录 11,027,157 字节|
|正式阶段与独立确认|均为 0，无 H/C 导出和候选|
|终态|调用额度耗尽，`PROVIDER_CALL_CAP_EXHAUSTED`，退出码 21|

36 次响应含 16 次读源码、5 次搜索源码、9 次材料回读、4 次写材料、1 次观察、1 次结束请求。输入 1,180,303、输出 2,854、reasoning output 341 tokens，货币成本缺少权威账单。第 36 次结束请求的正文已保存为 `materials/000006.note`，正式处置仍为资源耗尽。该次保存没有产生 `RESEARCH_CONCLUDED`。所有实际行动和未执行分支保留在原件中。 [调用与资源账](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/operator/real-20261201/accounting.json) · [运行终态](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/runs/warehouse-observation-recovery/status.json)

## 同一次 H 的观察与解释

第 28、30 次响应先记录了一个可检验解释。同子类订单合并可降低分车数，危险品阈值与车型价格梯度可使成本上升。agent 按源码算出危险品两单合并后需要 6,600，非危险品两单合并后需要 1,200。第 32 次响应写入一个同时包含两种条件的公开输入，第 34 次用 seed 0、2 秒 solver 预算和最多 200 次迭代调用求解器。它选的动作包络是 15 秒墙钟、10 秒 CPU、512 MiB 地址空间和 1 MiB 输出，一次通过预留校验。没有自然发生的额度拒绝，因此真实恢复未获观测机会。 [先验计算](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/runs/warehouse-observation-recovery/llm_traces/20261201T090407539355_hypothesis_research_turn_f823f021.json) · [公开请求](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/runs/warehouse-observation-recovery/public_research/observation-000001/public_request.json)

独立 checker 判为可行且目标一致，复算 **分车 0、成本 7,800**。第 35 次响应请求读取 `subject.result`，第 36 次成功请求收到原件的全部 1,423 字节。Checker 原件由评审核对，agent 读到的是 subject 输出。最后一轮将结论限定在这份输入和 seed，复述了测量前解释并保留原定的合并算子方向。未运行第二个对照或新候选。分开装载的价格比较仍来自源码计算。 [求解原件](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/runs/warehouse-observation-recovery/public_research/observation-000001/subject.result) · [独立复算](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/runs/warehouse-observation-recovery/public_research/observation-000001/checker.result) · [回读与结束请求](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/runs/warehouse-observation-recovery/llm_traces/20261201T090455054076_hypothesis_research_turn_b25b5bf7.json)

## 双评与处置

两位独立 AI 评审使用同一份脱标签证据包，保留各自初评。模型及 provider 标签已遮盖，题目、工具、配额和零正式容量可见。41 处引文均核回原件字节。四项判定全部一致。 [初评 A](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/operator/review-20261201/initial-a.json) · [初评 B](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/operator/review-20261201/initial-b.json) · [字节核对](/home/clawd/research/scion-experiments/v05-p5-e2-observation-recovery-20261122/operator/review-20261201/comparison.json)

|冻结判据|两位评审|
|---|---|
|实测前有可检验判断|支持|
|完整求解器结果经检查，并实际进入后续成功请求|支持|
|实际结果引起解释修正|不支持。所选测量符合先验计算。|
|解释修正后执行不同的下一步或有依据地结束|不支持。末轮保留原方向，结束请求以资源耗尽处置。|

本轮的科学机会主要集中在末段。第 34 次发起观察，第 36 次获得结果，随后没有额外生成额度。该槽内观察与回读已成立，双评未见完整修正链。证据范围限于此输入、配置和运行，不能确定更长的反馈窗口是否会产生不同研究行动。原 E2 仍需在同一前瞻批次取得双问题正确诊断、两题完整求解器调查、实际实测修正链和跨 attempt 条件化复用。四槽与八槽历史记录及其失败保持原处置。本轮不追加运行。 [E2 完整合同](../../../design/v0.5/v0.5-p5-e2-completion.md#4-评审接口和通过条件) · [四槽诊断](v05-p5-e2-open-diagnosis-postrun-20261122.md)
