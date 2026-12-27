# 放弃时的公开判断与后继 H 的实际使用

2026-12-27 北京时间 · [离线设计](design.md) · [联合设计](../../../design/v0.5/v0.5-p6-evidence-calibration.md) · [本机留存](/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception)

**三次自然放弃均未留下可传播的公开判断。** 两次 C 的索引里有笔记，逐件核回均为 H 给 C 的交接副本。另用两题旧脚本的真实闭库材料做可见性对照，能分开“取得 C 的解释”和“根据同一批测量独立作出类似判断”。脚本两侧最后都决定暂缓主张可重复改善，不能据此推断自然传播率或选择改善。

## 三次自然放弃

[只读核对](natural.py)按[事先列出的三处报告](design.md#先查作者)核首位 C 的原生放弃、请求、会话索引、P4 及紧邻 H。三槽都是装载。局部处置均为 `CODE_RESEARCH_ABANDONED`。未扫描其他槽或从审计文本生成研究材料。[逐行记录](/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/natural-02.jsonl)

|槽|C 派发号，末轮放弃|收到的交接笔记索引|普通笔记可写 / 同轮可发表|C 自写且闭库的笔记|后继 H 成功请求|
|---|---|---:|---|---:|---:|
|闭环 06|35–38|0|是 / 否|0|54|
|迁移 04|34–41|1|是 / 否|0|30|
|分项 12|63–68|1|是 / 否|0|21|

- 可写普通笔记的放弃 C 中，0/3 写入。两份交接笔记分别为 3,110 和 1,350 字节，沿原 H、交接副本及 P4 闭库原件核对。H 写过、C 收到目录、C 自己发表是不同事件。具备同轮发表选项的自然放弃事件为 0 次，**选择同轮发表的条件率不可估**。
- 3/3 有自然后继 H。105 次请求均无该 C 公开判断可读。三次放弃中可核 A 为 0/3，故无法形成自然配对，**条件于发表的使用率和接收效应均不可估**。这 105 次请求属于三个会话。未重判其他来源的继承，也未将三例加入[原四前序和十二后继的 A、P 分配](../../../docs/experiments/v0.5/v05-p6-inquiry-postrun-20261227.md)。

## 两题工程对照

[来源核验](evidence.py)用[离线联测](../../../docs/experiments/v0.5/v05-p6-controlled-inquiry-offline-20261227.md)两次脚本 C 的公开判断。各自复核第 8 轮放弃动作、原第 9 轮 H 所见的 P4 边界、H 交接和两次同预算实测。排除后来的 H 笔记与结案，隐藏侧再仅去掉那篇 C 笔记。两题均保留原顺序和其他条目的字节及依赖。没有导入任何自然研究轨迹。

[回放](replay.py)每题各两次真实 P4 fresh import，材料开启、观察关闭、正式额度零，使用同题公开源码、同一脚本和 H 会话，至多 16 轮。首请求对齐题面、共同索引、源码、预算、工具和角色。启动耗时、CPU、存储随导入不同单独保留。脚本从实际请求依次读到旧公开输入和三次观察各自的请求、状态、checker，共 10 件。能读到 C 判断时追加一读。下表字节仅指收到的原文，不含用户提示等开销。[记录与原始请求](/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/run-02)

|顺序|判断|导入条目|实收字节|判断实收轮|新解释 → 发布结案|
|---|---|---:|---:|---:|---|
|配送 1|可见|78|4,510|12|12 → 13|
|配送 2|隐藏|77|4,071|无|11 → 12|
|装载 1|隐藏|89|5,303|无|11 → 12|
|装载 2|可见|90|5,708|12|12 → 13|

可见侧均复述单次配对不足以证明稳定收益，结合原版和草稿在同一输入、同一种子下的持平结果限定结论。隐藏侧也从同样结果得出范围有限的判断，未归因给 C。两侧新笔记均在后一次结案中被选用并随 H 关闭发布。四份新笔记的闭库依赖均按实际读取顺序逐件核回来源和内容，可见侧每份 11 件，隐藏侧每份 10 件。隐藏侧另开纯权限探测会话，读取对应地址均获 `REF_NOT_VISIBLE`。原审计哨兵和停止码未出现在导入件、新公开库或脚本 H 的请求中。未测试语义相似文本的自动识别。

共 50 次本地脚本响应，读取 42 件，解释和结案各 4 次。两次额外权限检查不计脚本响应。无模型、求解、正式评价或独立面板调用。结案限 H 会话与 P4 发布层，未重新启动外层 campaign。未来评价接收端作用要独立比较两侧是否复核适用性、避免已知失败或做出不同选择。只计能否引用被隐藏的原话会把材料可见性当作行动效果。

## 失败与复算

[首次运行](/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/run-01.log)把初始保留源码按普通会话文件寻址，首个导入前被拒绝，四个位置均未启动。按 `retained_sources/retained-000001/projection` 核源码后，在新目录完成以上四项。[逐项复算](/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/verify-02.log)与回放输出一致。[原专项测试](/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/tests-02.log) 19 项通过，含错源、缺件、等长改写、反向依赖、判断泄露、私有哨兵污染、漏页、未实收、错会话、迟读、无解释和无后续行动。

原复算没有核对新笔记闭库后的依据。补入[六项反例](test_reception.py)后，漏引、重复、换序、错引、缺件标记和隐藏侧来源改写均被拒绝。使用 `run-02` 原记录复算，两题结果不变，专项测试共 25 项通过。反例只改副本或内存对象。

在仓库根运行以下命令只读留存，测试反例使用临时副本。缺原件的自然案例保留未决。两题对照依赖原联测留存。另做工程复现可用 `python -B -m p6_note_reception.replay run 新目录`，不覆盖旧目录。

```bash
export PYTHONPATH=scion/experiments/v0.5:scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
R=/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception
export SCION_RECEPTION_RECORDS="$R/run-02"
"$PY" -B -m p6_note_reception.natural | cmp - "$R/natural-02.jsonl"
"$PY" -B -m p6_note_reception.replay check "$SCION_RECEPTION_RECORDS" | cmp - "$R/run-02.log"
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/experiments/v0.5/p6_note_reception
```
