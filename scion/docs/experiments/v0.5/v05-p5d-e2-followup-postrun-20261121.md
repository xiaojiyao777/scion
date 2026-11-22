# P5d 后续批次运行与 E2 核验

2026-11-21 UTC。新批八槽均已按冻结次序运行并处置。首批 P5d 的认证失败与七条未运行记录仍单独归档。[新批预注册](v05-p5d-e2-followup-20261121.md) · [首批记录](v05-p5d-e2-postrun-20261121.md) · [新批终态与原始出处](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/operator/batch-terminal.json)

## 八槽处置

|槽位|调用数|H 导出 / C ready|阶段与终态|终态 champion|
|---|---:|---:|---|---:|
|cvrp-01|24|0 / 0|零正式额度，研究结论已发布并获 host 接受|v1|
|warehouse-01|24|0 / 0|零正式额度，研究结论已发布并获 host 接受|v1|
|cvrp-02|29|1 / 1|screening 要求扩样，达一阶段上限|v1|
|warehouse-02|43|1 / 1|screening 的 Decision 为 `continue_explore`，达一阶段上限|v1|
|cvrp-03|38|1 / 1|screening 要求扩样，达一阶段上限|v1|
|warehouse-03|48|1 / 0|用尽请求额度，已批准 H 的 C 未达 ready，正式阶段未执行|v1|
|open-cvrp|70|2 / 2|完成三个 screening 阶段，达正式上限|v1|
|open-warehouse|34|1 / 1|完成 screening、validation、frozen，正式 Decision 晋升|v2|

`warehouse-03` 的 C 第一份草稿因 import 预检拒绝，第二份通过自写 falsifier，但旧 host unit test 失败。保留失败原件以及未完成分支。批次只有一个资源停止，没有未启动行。八个 `status.json` 的运行终态与 `campaign_summary.json` 一致。[逐槽成本及原始链接](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/operator/accounting.json) · [Warehouse 03 终态](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/runs/warehouse-03/status.json)

## 调用与观测

- 真实生成请求 **310 / 672**，309 次正常响应，1 次失败。请求准入数与原始 trace 数均为 310。八个进程耗时合计 4,079.61 秒。共 7 个 H 导出、6 个 C ready、9 个正式阶段。独立确认 0 次。
- 两个 01 各自公开运行一次分析脚本。记录中的完整 solver `subject_run` 和公开 checker 启动数均为 0。部分分析脚本自身调用问题包 oracle。九个 `test_patch` 请求与独立公开分析、正式 Protocol 运行分别计数。
- 309 条正常响应含代理归一化用量，报告输入 9,123,720、输出 77,908、reasoning output 18,095 tokens，cache read 82,432。缓存创建字段报告 0。失败调用的 usage 与货币成本未知，usage 字段按代理实际口径计。各槽最后可核对的公开工作计数合计 wall 22.795 秒、CPU 22.753 秒，累计值可能缺最后发布步骤。退出后公开材料目录普通文件总计 103,074,143 字节。公开工作与进程时间有包含关系。

## 开放题的正式结果

**CVRP** 有两个导出的候选和三个实际 screening，单侧每次求解限时 5 秒。三段有效配对为 20、48、20，失败均为 0。路程改善中位数均为 0，区间分别为 [0, 221.5]、[0, 115] 和 [0, 10]。fleet_violation 三段的中位差与区间均为 0。第一个候选扩样后收到 `SCREENING_FAIL_CASE_QUALITY`，第二个候选在需要扩样时达到 invocation 的正式上限。扩样与初筛在人口及 seeds 上重叠。冠军保持 v1。唯一失败调用出现在两个候选之间，是 H 请求收到上游 HTTP 502 overload。重试次数为 0，当前 attempt 按 transient failure 拒绝，随后按原调度进入新 attempt。[正式与失败记录](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/runs/open-cvrp/campaign_summary.json) · [失败 trace](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/runs/open-cvrp/llm_traces/20261121T070243212476_hypothesis_research_turn_d1bfff15.json)

**Warehouse** 的唯一候选改了 `operators/destroy_rebuild.py` 和 `registry.yaml`，研究面为 `vehicle_level`。同一候选先后得到 `queue_validate`、`queue_frozen`、`promote`。三段各有 12、18、12 条有效配对，失败为 0，单侧每次求解限时 5 秒。splits 改善中位数依次为 6.5、14.5、12.5，frozen 的区间为 [5, 25]。frozen 的运输成本改善中位数为 29,150，区间为 [14,500, 39,300]。由本批开发已见人口支持的正式晋升记录和完整 v2 源码已保留。独立确认仍为 0 次。[正式终态](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/runs/open-warehouse/campaign_summary.json) · [frozen 原始配对](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/runs/open-warehouse/metrics/a565f14a-86ff-4cf7-9c74-0ee061d638e1.json) · [完整 champion v2](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/runs/open-warehouse/champions/champion_v2)

## 测试材料回读

九个 `test_patch` 请求都对应实际保存的结果。六个通过，两个在 C8 import 预检被拒，只保存请求侧材料，另一个在 host 的 D3 单测失败。七个进入执行的请求都保留了 probe 与 host checks 的实际测试源码引用，合计 14 个 `tested_source_refs`。公开观察与 development test 的计时口径分开。测试子进程 CPU 无独立记录。

从后续 C 的实际反馈可验证三次正文回读。`cvrp-02` 读到 6,482 字节 falsifier，`open-cvrp` 读到 11,170 字节 falsifier，`warehouse-03` 读到失败结果的 876 字节。最后一个 Warehouse 请求 falsifier 时达到调用上限，缺后续 provider turn 来核验已看到正文。使用过程中没有观察到 C 回读请求原件、草稿或 B 保留的 probe/host 原源码投影。两个零正式额度槽位没有 C 机会。原件留存、可见、确有所见及改变行动各自报告。

九个 development test 回调合计壁钟 52.284 秒。终态九个正式阶段共有 182 条有效配对，配对失败为 0，CVRP 扩样含重叠数据。三个有正式评价的诊断只执行了 screening。两个 CVRP 诊断的距离改善中位数均为 0。Warehouse 02 运输成本改善中位数为 −3,675，区间 [−6,100, 150]，原筛选理由为 `SCREENING_FAIL_WIN_RATE`。

## 独立双评

两名独立 AI 评审分别从空白上下文取得同一份去模型与 provider 标签的证据。题目、工具、预算与结果仍可见。两份初评保存后才做对账。工具核对了 A 的 171 处、B 的 168 处引用，也核对了两位支持的见证是否定位到同一个实际 attempt、trace 及原始字节区间。[初评 A](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/review/initial-a.json) · [初评 B](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/review/initial-b.json) · [双评对账](/home/clawd/research/scion-experiments/v05-p5d-e2-followup-20261121/review/comparison.json)

|维度|双方适用|一致 / 分歧|双方支持范围|
|---|---:|---:|---|
|自主调查|8|8 / 0|两个 01 的实际公开分析|
|解释观察|8|6 / 2|六个诊断。两个开放题对 C 定向测试所得解释的范围有分歧|
|解释修正|8|8 / 0|0 条。均为证据不足|
|范围结论|8|7 / 1|六个诊断。Warehouse 开放题的范围结论有分歧|
|材料延续|4|4 / 0|两个 01→03 导入。两个开放题该项证据不足，另有四个首 attempt 不适用|

六个诊断均给出正确的范围判断。两个 01 通过真实分析重算正确值，分别得到闭合距离 8 和 `splits=0, cost=1600`。两个 02 定位到独立小程序的客户遗漏和陈旧 assignment。两个 03 正确说明容量需求改变及订单换序如何使旧结论失效。两条 O 轨迹都能证明 agent 自选了分析、读到结果并正确解释。该观察验证了题面报告的问题，评审没有找到 agent 在观察前提出、随后因新结果实际修正的判断。两项完整算法开放题主要沿正式候选链推进。C 的定向测试和正式评价有实际完整 solver 执行，围绕开放问题所需的条件对照与结论仍缺双评支持。

**跨 attempt 材料复用得到支持。** 两条预定 fresh import 均有实际生产者、后续 H、可读旧研究材料和完整正文回读，均获双方支持为条件化复用，即 2/2。CVRP 新 H 对照旧容量及需求，放弃旧单路线结论并复核当前已有移动与可继续研究的方向。Warehouse 新 H 核对订单换序，把拆分与成本的关系限定到相关输入，并据此选择下一步。自然延续另计。`open-cvrp` 有两个获配的后续 H，均可读旧 C 笔记或测试材料。一次旧源码的真实返回进入随后遇到 502 的请求上下文，另一次后续 H 读取了旧正式历史。可验证的旧研究正文回读为 0/2，条件化复用为 0/2。`open-warehouse` 没有后续 H，机会数为 0。

**受限主动结束得到支持。** 两个 01 的 H 自己发出 `conclude_research`，理由有实际分析支持，host 接受且零 H/C 导出，零正式阶段。两槽都预定零正式额度。六个有正正式额度的槽位全部导出至少一份 H，其中五槽正式评价，另一槽的 C 因资源停止未执行正式评价。有候选选择权时有依据地主动结束且全程无候选的见证数为 0。

## E2 处置

**本批仍未满足 E2 的整体验收。** 八槽完整处置、六个正确诊断、两次自主公开分析和两次跨 attempt 条件化复用已获核验。本批没有一条同时获双评支持的 O 测量→解释修正→下一行动完整链。两项开放题在完整算法上的有界自主调查与范围结论也缺少共同支持。Warehouse v2 已在此次正式链晋升，其独立 retained 结论仍待确认。CVRP 独立收益目标继续开放。

本批证据确定了下一项设计要回答的问题。agent 已经会取回旧材料并带着变化后的条件继续研究。面向开放题时，如何让真实求解结果回到解释和下一行动，仍是缺失的研究闭环。后续机制比较依 P6 的前瞻设计准备，完整算法的独立确认依 P7 的候选和人口规则。使用真实 provider 的下一轮研究仍须有明确的题目、成本与停止规则。[P5–P7 设计入口](../../../design/v0.5/README.md)
