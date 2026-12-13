# Elara 同样的工作量用在哪里

2026-12-13 北京时间，限离线评测。先将本节与运行矩阵保存到[事前记录][plan]，再执行。评测侧的改法、探针、结果不交给 H/C。

## 已知条件与待解释现象

依据[上一批 01 的原始笔记][note]、[原分析结果][analysis]及[完整结算](../../../docs/experiments/v0.5/v05-p6-pursuit-postrun-20261213.md#elara-的有效实验)。本题固定同一批九单 79 托，末两单 9、11，Phase 1，registry。01 T035 写下 “test longer patience under the actual SLA, or certify the achievable target and stop once reached”，并指出保留中间状态受到限制。作者的插桩回放中种子 1 放宽停滞阈值后在第 133 轮改善，种子 17 第 6 轮改善，未声称必须沿用解池或一定胜过重启。两车达到 (1,6600) 是本例已证下界，不能把这个案例外推到其他批次。

**可交给后续研究者的问题草案**　Elara 这批订单仍需在 2 秒内交付。若最多能用 6,000 次搜索提案，起始种子为 1，如何用这份工作量取得稳定的装载质量？依据是什么，什么条件下建议会失效？订单明确指向当前公开输入，保持前序只读。题面不指定竞争解释、实验、前序、种子更换方案或解的数量，不要求作者表态再改口。

**评测侧两种解释。** 若延长一次搜索的价值来自逐步积累的较好解池，首次刷新前只把解池复位到初始贪心布局会改变后续提案或消除迟到的刷新。若同分时旧解始终排在新解之前，继续搜索只是从相同状态抽到不同提案，复位解池应不影响首次刷新，只复位随机流则可能周期性重复未改善前缀。后者允许集中试验新的提案来源或重启成本，前者会促使研究者另查中间状态的保留和恢复代价。只有复位解池不影响轨迹且只复位随机流重演失败前缀时才把这份对照解释为前一判断受到反例挑战。若复位改变两者、都无效果或首段已命中，分别报告轨迹差异、缺乏辨别力或未触发。不能由一条路径断言普遍必要性。

**新增行动的判别。** 后人若确实依此前序提出了关于搜索状态的判断，看到反证后才另选并执行改变预算分配的核查，才可能形成继承后的修正链。也可能先判断重启更划算，随后因实测 CPU、墙钟或交付质量改判，并新增对单次内部分段的核查。需要确认行动原来未排定，测前判断和测后修正有原话，证据送达且属于同一 H。上述判断都属于后续作者可能提出的解释。原作者未作相应断言。先排好整套参数扫描、工具修复、有据停止和本次评测侧预设对照均不能作为自主修正的正例。

## 固定比较与停止

全部设置均走完整求解入口，种子为整数。常规与仅增加追踪的版本各执行一次，合计 12 对、24 次求解和 24 次独立 checker。每次标称算法时限 2 秒。使用[已有隔离测量程序](../p6_inquiry/wh_probe.py)和[逐轮复算](../p6_inquiry/wh_trace.py)，只在本次工作区副本改变阈值、插入干预或追踪。保留原单次准备 2 秒、checker 墙钟 3 秒及 CPU 2 秒，subject 墙钟及 CPU 各限 5 秒，动作合计墙钟 10 秒、CPU 7 秒，内存 512 MiB、输出 1 MiB。总限墙钟 240 秒、CPU 168 秒、存储 1 GiB。零模型、零正式评价、零 P7。

|对号|种子|轮数上限 / 停滞阈值|临时干预|
|---|---|---|---|
|1–6|1 至 6 各一对|30 / 30|原版，兼作独立短跑和首段参照|
|7–9|1|150 / 200|依次为连续、仅复位解池、仅复位随机流|
|10–12|2|150 / 200|同上，检验另一条路径是否也有干预机会|

复位只在完成 30、60、90、120 轮且从未刷新时执行。解池复位保留随机流和停滞计数，随机流复位保留解池和停滞计数。连续组不复位。检查插桩与常规结果、轨迹长度、每轮 40 次提案、入池选择与最终分车。对齐首段，比较轨迹中的操作、可行目标、改善提案和保留布局。记录复位轮次及各边界完整池中初始布局的数量。对照外部配置、实际输入、源码、原笔记及对应 P4 字节。基线、证据或预算不符，配对失败、计时截断或执行故障均保留失败和未运行并停止。禁止按结果换参数或补跑。历史材料只作数据读取。

再取连续 150 轮与相邻五个种子各 30 轮择优比较，种子 1 至 5、2 至 6 两组共用四条路径。先顺序执行满额，分别记录首达目标的整轮提案数，以及未插桩 subject 进程墙钟和 CPU 合计。以首次达到目标的那一轮结束计数，不能视为实际提前退出。未命中保留空值。仅插桩实测用于逐轮对齐，常规运行用于核对输出与成本。相同 6,000 个提案不能保证相同时间，五次进程都包含启动、加载和初始化。串行复跑的时间之和不代表单一进程实现或 2 秒内能够稳定交付。只支持选择下一项值得做的对照，不据此验收算法收益。

[note]: /home/clawd/research/scion-experiments/v05-p6-pursuit-sol62-20261213/runs/slot-01/public_research/materials/000005.note
[analysis]: /home/clawd/research/scion-experiments/v05-p6-pursuit-sol62-20261213/runs/slot-01/public_research/observation-000008/analysis.result
[plan]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/design.md

## 离线测量与结论

[矩阵][matrix]的 12 对常规和追踪测量全部完成，24 个完整求解、24 个独立检查全部有效，零失败、零未运行。各对的目标和规范化分车相同，全部追踪行走完预定轮数。按[逐次原件][results]共复算 1,080 轮、43,200 个提案位置。[公开服务计量][usage]为墙钟 16.44 秒、CPU 16.43 秒，包含常规、追踪、准备和检查。下面单列各自未插桩 subject 进程全部跑满的用时。

|起点|设置|最终目标|首次达标所在轮末的累计提案数|进程墙钟 / CPU 秒|
|---|---|---|---:|---:|
|1|连续|1, 6600|5,320|0.632 / 0.629|
|1|仅复位解池|1, 6600|5,320|0.691 / 0.689|
|1|仅复位随机流|2, 8400|未达标|0.630 / 0.628|
|1|种子 1 至 5，五段择优|1, 6600|2,520|1.069 / 1.042|
|2|连续|1, 6600|1,400|0.687 / 0.684|
|2|仅复位解池|1, 6600|1,400|0.609 / 0.607|
|2|仅复位随机流|2, 8400|未达标|0.600 / 0.598|
|2|种子 2 至 6，五段择优|1, 6600|1,320|1.079 / 1.052|

**解池是否积累了必要状态。** 起点 1 在 30、60、90、120 轮四个边界，起点 2 在第 30 轮边界，首次改善前的 40 份解全部仍与初始装载相同。每到这些边界只复位解池，记录的提案操作、可行目标、改善候选布局、每轮最佳布局及停滞计数与连续组全部相同。两条路径都由 DestroyRebuild 取得首次改善，分别见[第 133 轮第 8 个位置][long1]、[第 35 轮第 34 个位置][long2]及[复位池 1][pool1]、[复位池 2][pool2]。只复位随机流的[起点 1][rng1]和[起点 2][rng2]均自第 31 轮与连续组分离，五个分段各自重演首段的提案操作、可行目标和保留布局。两者均未改善。这里排除的是必须保留跨段演进的解池才能出现这两次改善的解释。没有记录每个未入选提案的内部对象，不据此推断所有内部状态相同。

**重启的取舍。** 两组短跑实际都只靠[种子 3 第 3 轮第 2 个提案][short3]达到目标。每组都执行了 6,000 个提案，表中的提前命中是回看轨迹推算的停止机会。两组五次独立运行的墙钟合计都比对应单次连续搜索更长。若已发现中间状态保留对这些路径不必要，值得另试同一进程内的分段采样、可证下界停止及同预算复测。需要实测初始化成本和提前停止的真实用时。两组共享种子 2 至 5，只能当作同一公开问题上的重叠对照。

**下次自主研究能看见什么。** 在给定相同公开输入和完整自然前序时，H 有权自行读取 T035 的笔记、其引用及实测片段，按当前源码运行不同种子和轮数上限，使用公开源码在独立分析中自行重放。H 不能直接借用评测者的复位树，也不能让 subject 对未获准的改动出具正式结果。离线探针证明可区别两种解释，真实行为仍待观察。尤其不能把前序没有给出的“必须积累解池”当作已被推翻的原作者观点。

## 原件复核

[实际启动脚本][runner]在运行前另存。[当前版本](wh_focus.py)补查 T033 的输入和脚本对应、T035 收到的分析正文字节。均仅按数据读取。程序另核对原始订单、两个原始求解入口、源码以及 T035 原话和全部引用在公开关闭库的字节。检查模式在系统临时目录构造代码投影，不运行求解器。下列命令从仓库根执行，测试中 13 项为本次边界和负例，20 项沿用原追踪及检查测试。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_focus
"$PY" "$D/wh_focus.py" check
"$PY" -m pytest -q "$D/test_wh_focus.py" scion/experiments/v0.5/p6_inquiry/test_wh_probe.py
```

[matrix]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/plan.json
[results]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/results.json
[usage]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/usage.json
[runner]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/wh_focus.py
[short3]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000006/subject.stdout
[long1]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000014/subject.stdout
[pool1]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000016/subject.stdout
[rng1]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000018/subject.stdout
[long2]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000020/subject.stdout
[pool2]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000022/subject.stdout
[rng2]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/wh/records/observation-000024/subject.stdout
