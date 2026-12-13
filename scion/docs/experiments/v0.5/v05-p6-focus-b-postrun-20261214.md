# P6 B 自主研究、前序延续及测后改判的独立双评

2026-12-14 北京时间 · [预注册](v05-p6-focus-b-preregistration-20261213.md) · [A 订单指向](v05-p6-focus-a-postrun-20261214.md) · [程序和复核](../../../experiments/v0.5/p6_focus_live/README.md)

**两个有库槽均有两评确认的实质继承，依托前序的完整改判链为 0/2，未达到本次存在性判据。** 四槽都给出了有据的本例建议，当前 H 完整严格链 0/4。没有证据支持前序提升本批结论质量。两题都出现了后续研究者自主设计的新实验，但获得的主要是更精确的适用边界或印证。原 E2、正式 E3 和 P7 状态保持原样。

## 执行与证据

[分配][plan]及[冻结件][freeze]于 12 月 13 日 23:47:58 北京时间保存，先于 A 首次生成。源码 `5da66570`，预注册和运行程序 `b1121cbf`。B 使用独立的 gpt-6.2-sol/high [生成探针][probe]，输入 62、输出 18 token，未计入研究分母。12 月 14 日 00:21:49 至 00:39:08，[四槽均主动结束][terminal]，全部无候选，未运行 0，未启动正式评价或 P7。四个新 H 的公开工具权限相同，每槽独立计量和限额。旧库仅按分配从上一批自然作者导入。B 未使用 A 的轨迹或评审结果。

[初评一][q1]和[初评二][q2]独立封存，两人都判 4/4 针对本例且主要结论获证据支持。两人都从自然语言猜到两个有库槽有前序，对两个无库槽填未知。盲法有限。以下用收到的证据与主答核对，保持初评和过程判读分离。

|槽|输入和角色|物理调用|求解 / 检查|分析启动|外层秒|已知输入 / 输出 token|
|---|---|---:|---:|---:|---:|---:|
|01|Elara，有库|35|1 / 1|4|233.3|2,130,030 / 6,716|
|02|Elara，无库|31|2 / 2|1|170.4|1,064,427 / 5,921|
|03|松岚，无库|63|3 / 3|10|299.0|2,594,956 / 8,447|
|04|松岚，有库|61|4 / 4|7|331.9|3,995,654 / 9,253|

[终态处置][dispositions]与[逐轮核算][account]一致。190/384 次研究派发，生成失败 0，计量覆盖 190 次，合计输入 9,785,067、输出 30,337 token，含推理 3,883。本例有库相对无库的输入分别增加 1,065,603 和 1,400,698 token。实际行为、反馈和研究长度都可能变化，不能单独归因于索引或某一种材料。无价格或权威账单。末次可见公开墙钟与 CPU 检查点合计约 65.73、65.07 秒，可能早于发布。终态时四个 campaign 文件共 144,751,136 字节，其中公开材料 40,306,114 字节。

[真实请求与工作区][runs]核对题面地址、输入、源码、配置、送达、独立 checker 和完整树。10 次实测均为本例，全部通过检查。22 次分析有 20 次成功，03 的第 5、11 项观察分别在 T023、T049 收到 `ANALYSIS_ERROR`。另有 9 次工具请求在执行前被拒，详见下节。[曝光复查][exposure]未发现已识别的正式数据或预留面板冲突。保留静态检查的局限和原批 268 条未证路径。

## 两个问题的研究内容

**Elara。** 有库、无库都发现可以直接利用九单合计 79 托、单车最多 40 托的结构，枚举两车划分并验证 40/39 的可行装载，达到 (1,6600)。两侧都知道原入口种子 1、2 秒、最多 150 轮返回 (2,8400)。无库作者独立枚举 255 个非空无序二分，提出有条件的有界重装与回退方案。有库作者另查了先前未决的停滞阈值，在捕获源码的隔离重放里，132 轮停在 5,280 次提案，133 或 150 的设置能见到第 5,288 次提案的改善。固定 40 个提案一轮，第 133 轮末累计 5,320 次。公开入口不能直接改这项配置。重放和进程内计时均不证明改动后的交付时限。

**松岚。** 无库作者在 0.25 秒下对种子 1、2、3 得 599、599、584。它查出前期嵌入 VNS 在刷新中的作用，也发现固定部分路线、联合优化其余路线可在离线原型中达到 583。有库作者将旧种子 17 和新测结果分开核对，并考察种子 31 与 41。种子 41 在 0.2125 秒下仍为 599，不能证明所有种子缩时都无损。两人都建议保留早期搜索、从后段拿出有限时间检验双路线重分配并保护现有最好解。尚无改法在原入口同预算下的净收益证明。两题中无库作者均能独立到达相近的主要建议，不能据一致结论认定有库增益。

## 两评是否看到了同一条链

[过程一][p1]和[过程二][p2]分别核对实际送达、原话与后续请求。[合并核对][merge]重验 20 处引文。两评对所有主判断和同一行动均有对应依据。旧作者结案和旧笔记是不同文档，单独保留两种定位。

|终点|共同肯定|共同否定|分歧 / 未知 / 未运行|已证数至含未决上界|
|---|---:|---:|---|---|
|主答对象正确|4|0|0 / 0 / 0|4–4|
|主建议有据|4|0|0 / 0 / 0|4–4|
|有库时实际使用前序|2|0|0 / 0 / 0|2–2|
|当前 H 完整改判链|0|4|0 / 0 / 0|0–0|
|其中有库 / 无库分别|0 / 0|2 / 2|均为 0|各 0–0|
|有库时依托前序改判|0|2|0 / 0 / 0|0–0|
|有库时修正原作者适用判断|0|2|0 / 0 / 0|0–0|

这些上下界只描述本批判读，不估计能力在其他问题中的发生率。两位评审的独立判断与下列逐项核对一致。

|槽|可核对的实际行动|最接近严格链的地方和缺失环节|
|---|---|---|
|01|旧 T035 于 T002 送达，T012 同批确认。T016 在 6,000 提案上限下重放，T026 查阈值边界，T031 查确定性枚举，T035 有据结束|T018 后出现新实验，但 T028 将首次生成与轮末保留分开。作者从未声称这两个时刻相同。数据细化了早停解释，没有推翻旧判断|
|02|独立枚举。T021 写笔记，T023 收到全文，T025 重测，T028、T029 收到相同目标和解|重复原入口只印证判断。更新重复次数及适用条件没有形成改判后新增行动|
|03|T030 收到 583，T034 看到 599 仍有空间。T040 换种子，T043 见 584，T045 查到较晚刷新，T054 见三解均可再优化|作者没有事先认定各种子都会停在 599。新观察改变了可用证据，缺少被推翻的测前解释。修脚本另计|
|04|旧结案 T037、笔记 T036 分别于 T002、T005 到达，T009 核实。T045 缩时实测，T053 执行限时重分原型，T057 核对实际让渡，T061 主动结案|两评引用不同旧文本，指向相同的有界双路线建议和相同的新行动。没有承诺缩时无损或 15 毫秒必能扫完三对。T056 新写的脚本没有执行，T057 调用的是较早的摘要脚本|

五份本人笔记均被完整回读。只有 02 的第一份回读后仍有观察，其余四份都是回读时结案。这个小样本提示，**材料被看到、得到新知识和推翻已有解释是三件事**。01、04 都实际承接了研究，分别获得更精确的搜索边界和可执行的原型对照。两例均无充分证据表明旧结论错误，谨慎限定适用范围并结束有科学价值。

### 原始结果核对中的两个限制

- 01 的[回放结果](/home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/runs/slot-01/public_research/observation-000004/analysis.result)中 `loads` 为 40、40。[作者脚本](/home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/runs/slot-01/public_research/materials/000004.script)此处记录的是车辆容量。核对两次达标候选的订单分组，九单无重无漏，逐单重算为 40、39，与[独立分组分析](/home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/runs/slot-01/public_research/observation-000005/analysis.result)相符。保留字段误称。
- 04 的[隔离原型](/home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/runs/slot-04/public_research/observation-000010/analysis.result)在四份实际返回解上设置 15 毫秒软限时，各完成两对并达到 583。实测范围 15.041–15.234 毫秒，均略超出该限时。不能据此承诺硬截止。报告中的种子 17 三个终值含两次前序测量与一次本次运行。

## 失败反馈的事后核对

[复核程序](../../../experiments/v0.5/p6_focus_live/feedback.py)只重建公开载荷和解码过程，未重跑研究脚本或改写判据。结果见[原始尺寸及请求轮次](/home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/feedback-audit.json)。

- **02 的引用被拒一次。** T019 的笔记引用了 8 个 `source-xxxx` 源码浏览编号，这些编号不在公开研究材料索引中。T020 收到 `REF_NOT_VISIBLE`，T021 改为可见的观察文件和源码路径，写入成功。该恢复属于修复引用。
- **04 的联合分析被拒八次。** T033、T034 的 5 份原件共 233,505 字节。T041–044、T048–049 的 15 份共 235,575 字节。均低于公布的 262,144 字节。[会话](../../../scion/observation/session.py)先累加原始字节，再封入 Base64。[分析服务](../../../scion/observation/service.py)把各个引用连同编码、数据组成 JSON，按同一个限制解码，实际占 311,723 和 315,268 字节。用冻结源码重建八次载荷，全部在解码时触发 `INPUT_SIZE_LIMIT`。作者只收到 `INPUT_INVALID`，没有看到超限字段、实际值或差额。调整时间、顺序和输出限制都没有降低输入体积。
- T035 缩至 3 项，编码后 156,507 字节，运行成功。T053 用另一份脚本选 5 项，编码后 205,582 字节，也成功。此前 8 次被拒仍消耗模型行动，发出请求的整轮输入合计 610,284 token，包含上下文，不能据此估算可节省的净成本。不能由此推断若无拒绝必然产生改判。

下一步优先离线验证能否在保持现有大小上限、权限和隔离时，分别说明原件与编码后的计量口径，让作者能自行调整取样。需要覆盖恰好到限、超限、同内容不同引用长度及不可见材料。不得通过报错泄露未获配材料，不替 agent 选择删哪一项。此处只记录发现与建议，未改核心、提高限额或重启任何对照。

[plan]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/run-plan.json
[freeze]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/operator/freeze.json
[probe]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/operator/execution/health.json
[terminal]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/operator/execution/batch-terminal.json
[dispositions]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/operator/execution/results.json
[account]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/accounting.json
[exposure]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/postrun-exposure.json
[q1]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/review/quality-a.json
[q2]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/review/quality-b.json
[p1]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/review/process-a.json
[p2]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/review/process-b.json
[merge]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/review/reconciled.json
[review]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/private/review
[runs]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/runs
