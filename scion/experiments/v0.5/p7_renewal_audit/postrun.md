# 第三批 P6 分段终态的 P7 交接与独立性复核

2026-12-26 北京时间。按[第三批预注册](../../../docs/experiments/v0.5/v05-p6-formal-renewal-preregistration-20261214.md)、[分段修订](../p6_segment/amendment.md)、[预留规则](../../../docs/experiments/v0.5/v05-p7-private-confirmation-freeze-20261201.md)和[独立确认设计](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md)核对原件。两份 P6 评审尚未封存时完成准备，未读取评分。原有[预留六槽复核](README.md)按 12 月 15 日的历史快照保留。

## 300 槽的处置

[第一段原始交接][original]保留 165 槽已运行及 135 槽未运行，停止原因仍是人工中断。第二段只映射原第 166–300 槽。逐项核对原分配、运行参数、顺序、输入、额度及原生终态，重定位项限于记录的输出、临时目录和段内编号。[修订后交接][handoff]使用原分配的 300 个位置，每个位置只计一次。另用冻结 P6 CLI 的 `handoff` 独立导出，300 行逐项相同。该合表不作原批连续运行声明。

|范围|分配|正式阶段|进入过可达路径的槽|可提名|无候选|提名不完整|
|---|---:|---:|---:|---:|---:|---:|
|第一段已运行|165|627|161|66|87|12|
|第二段已运行|135|516|135|47|75|13|
|分段合计|300|1,143|296|113|162|25|

300 槽起点均允许走完最短路径。按[逐候选路径][nomination]计算，574 条正式路径中 300 条进入时尚有足够阶段数，274 条当时已不足。每槽曾到达的最远阶段分别为冻结 150、验证 49、初筛 97、未进入 4。资源停止的 31 槽中，35、39、134、162、212、248 已在停止前晋升并完整留存，仍按规则提名。余 25 槽保留提名不完整。过程得分不参与筛选。

按[源码留存表][sources]逐槽核对 291 个冷存卷及 9 个在线槽，1,113 份保留副本与对应工作树按固定入口的普通源码规则逐文件比对，排除字节码和测试缓存。60 个槽中缺失的 61 个候选工作区照录，均未用于晋升。对压缩卷核对登记路径、压缩字节、卷内成员和待核文件内容，冻结提名器使用保留原绝对路径的内存只读视图，原生阶段、控制路径和比较规则保持。公开评审树不解包、不覆写。预留及末组在线槽另与未适配的原生提名器交叉复算。

## 预留、入口与代价

第 4 槽 Warehouse 和第 10、11、12 槽 CVRP 共四个终态 v2 按同槽原完整起点完成[固定入口检查][prepared]，四份 `--check` 返回 `PREPARED`。问题 spec 相对冻结模板仅变更为本次源码的 `root_dir`。第 4 槽保留两处差异并显式验证标准注册表导出。另三槽均只变更局部搜索文件。第 5、6 槽无候选，其他 109 项提名没有确认额度。[全分配处置][dispositions]逐行保留未执行原因和四个预留比较的全部未开网格。

|比较对象|次数|含安全 canary 的计划配对|进程上限|名义秒|含保护秒|外层秒|
|---|---:|---:|---:|---:|---:|---:|
|Warehouse 同槽完整起点|1|101|202|1,010|4,040|4,320|
|CVRP 各槽完整起点|3|507|1,014|5,070|20,280|21,600|
|合计上限|4|608|1,216|6,080|24,320|25,920|

两题使用各自 12 个 frozen 和 12 个 retained 的原合成面板。三个 CVRP 比较共享面板，结论须分别限定为相对各自起点的增量。计划仍为串行、单侧 5 秒、15 秒保护、每进程 4,096 MiB、零生成及零重试。前置 gate 关闭后不补开下游格。曝光、边界和共享设施故障、资源上限或用户中止均停止并保留余行。未启动比较、求解或模型调用，费用表只反映上界。CVRP 相对原始 B0 的目标继续单列。

## 逐项曝光与证据边界

- 第三批[实际记录][observations]覆盖 1,143 份正式指标、13,474 次侧路径解析。第二段其中 6,104 次继续使用第一段的原只读正式输入，按原清单逐侧重核路径、字节、阶段与权限。B/C 的 7,092 条轨迹、960 份索引和 42 次观察中，493 个槽内去重回读区间可逐字节核验，其中 433 个区间覆盖完整正文。第三批实际与计划清单均未发现原生读取缺口。回读次数无法判断材料是否改变行动。
- 除预先登记的历史和两批正式台账，又将 12 月 13–14 日七次相邻诊断的 [40 槽实际记录][diagnostics]纳入排除范围。核对 1,973 条轨迹、402 次观察、6 份正式指标和 64 次侧路径解析，未发现原生读取缺口。
- 第二批 749 条引用在原位置已不可读。逐一流式核对 197、206、215、222 四个故障卷的目录和索引正文，确认每份索引实际指向登记的原 case。保留[原引用与卷内位置][incident]，仅在复算清单中补充归档位置。重新运行原生读取后该批剩余缺口为零。
- 第一批的 [268 条候选侧路径][missing]仍缺执行时原件，涉及 15 个 Warehouse 工作区、52 份阶段指标和 322 次路径使用。已重查原路径、留存副本和关联，另一侧与计划文件相等。原候选目录允许写入，无法用配对侧、事后重生成或重新求解补证。另对这 15 个目录做了[补充查找](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/operator/alternate-bindings.json)，首批去重归档清单和盲评原件映射均无对应候选树，相关 campaign 的 archive、workspaces 为空，事件库有 case 标识和指标引用，未见实际输入字节。

[汇总清单][summary]合计覆盖 10,599 个可核路径、292 个归一化键。包含 1,054 个冻结源码文件、101 个输入和配置文件，以及六个预留槽 12 棵完整树中的 3,054 个非缓存文件。静态核对覆盖原生结构化实例、可识别的脚本字面量、完整正文、路径和文件内容。任意编码、运行时动态推导及规范化规则以外的语义等价仍有局限。

## 为什么 CVRP 也未获独立确认准入

[面板复核][panels]中 Warehouse 双侧一致解析 41 个漏斗条目，CVRP 每个比较各 37 个。已核范围的路径、字节和归一化冲突均为零。只用可读记录时，四项均返回 `recorded_cases_disjoint`。该结果仅用于定位缺口。

[冻结原生读取器][native]在 `audit` 中一次合并全体可见记录，对每条比较使用同一组曝光证据。在 `population_audit` 入口直接保留全部缺证，未按工作区所属问题筛选。上一批对 [CVRP 人口及两个 Warehouse 比较](../../../docs/experiments/v0.5/v05-p6-replication-postrun-20261212.md)也按相同口径处理。历史目录名能定位任务类型，但无法证明原件内容。按冻结规则，**四项完整台账均返回 `unverified`**。共用的 268 条缺证只计一次，不能据此推断已有数据泄漏。

因此四项确认均保持 `not_run`，E4 尚未检验。[两份 P6 初评封存后的复核](/home/clawd/research/scion-experiments/v05-p6-segment-review-20261226/operator/after-reviews.json)已将 300 份处置与 P7 交接表和原始预检逐行比对。原预检中的评审待定条件已解除，四项仍受同一历史缺口阻断。若找到执行当时的原件或可核对的原生关联副本，应覆盖全部重复使用，再复核全局面板。若证据无法补齐，当前四项继续保留未验证处置。另设研究须在任何确认前重新界定并冻结可验证的隔离范围、数据及准入规则，保留本批历史，不能事后对本批增设跨问题豁免。

## 复算与失败记录

在原主机仓库根目录使用下列命令。所有写入位于独立评测目录，已存在的结果只比对，不覆盖。原卷、研究目录和评审目录不回写。以下入口未提供启动求解的参数。涉及评测面板的中间文件仅保存在评测侧。

```bash
set -eu
umask 077
PY=/home/clawd/miniconda3/envs/claw/bin/python
R=/home/clawd/research/scion-experiments
Q="$R/v05-p6-formal-renewal-sol62-20261214"
D=scion/experiments/v0.5/p7_renewal_audit
export PYTHONPATH="$Q/source/scion:$Q/source"
for phase in collect history nominate prepare population
do
  "$PY" -B "$D/postrun.py" "$phase"
done
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$D" \
  "$Q/source/scion/scion/tests/test_p6_mechanism_study.py" \
  "$Q/source/scion/scion/tests/test_p7_confirmation_audit.py"
```

首次重连第二批归档索引时，迭代结束后引用了末条证据的父目录名，两个输出同名。独占写入保护拒绝覆盖，保留[首次产物][collision]，后按原槽清单文件名区分四份报告，全部复验通过。第一次离线回归中，新测试传给模块读取函数的是字符串路径，触发一次 `AttributeError`，[166 通过、1 失败][regression1]。模块入口统一为 `Path` 后，[167 通过][regression2]。这些复算未改变原始研究数据、分配、阶段判据或独立性规则。

[original]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/original-interrupted-handoff.json
[handoff]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/handoff.json
[nomination]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/nominations.json
[sources]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/source-closure.json
[prepared]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/checked-comparisons.json
[dispositions]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/confirmation-dispositions.json
[observations]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/observations.json
[diagnostics]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/diagnostic-discovery.json
[incident]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/historical-archived-index-map.json
[missing]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/rechecked-historical-gap.json
[summary]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/summary.json
[panels]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/panel-summary.json
[native]: /home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/source/scion/tools/p7_confirmation_audit.py
[collision]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/failures/first-incident-label-collision.json
[regression1]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/regression.log
[regression2]: /home/clawd/research/scion-experiments/v05-p7-renewal-postrun-20261226/regression-2.log
