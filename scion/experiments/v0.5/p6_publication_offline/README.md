# P6 自愿发表与后继取用的离线复核

2026-12-27 北京时间 · [设计与 F01–F04](../../../design/v0.5/v0.5-p6-voluntary-publication.md) · [本地复算](/home/clawd/research/scion-experiments/v05-p6-publication-offline-20261227/recheck-03.json)

**现有真实记录只有一次可选同轮发表的自然放弃，作者没有发表。后继取用效果不可估。** 两题脚本均验证了自愿选择、公开写入、关闭、后继实际收到和之后的行动。脚本预定了选择，无法证明真实研究者会选择发表或据此改变判断。本次没有真实生成或正式评价。

## F01 作者与可投递原件

[只读复算](recheck.py)按[原选择器](../p6_falsification_live/pair.py)重建八个作者的逐项记录，核对批次终态、选材和未运行位置。03、05 未进入 C，01、02、04、07、08 没有自然放弃。共七个 C 会话均曾提供同轮发表。装载 06 第一次 C 第 26 轮选择放弃，零稿，公开动作尚余 128，未写普通笔记或同轮判断。其后 H 的 15 次请求没有该判断可读。09–16 对应的八个后继位置按条件未运行。不能把这八个位置计为未读或未用。

[指定的三次旧放弃](../p6_note_reception/README.md#三次自然放弃)均有普通笔记权限，无同轮选项，未写 C 笔记。两份 H 交接副本未计入。三个后续 H 分别有 54、30、21 次请求。旧三次和新一次分开列示。四处都没有可以独立遮去的自然发表原件。没有抽取审计理由、补写或换样。

## F02 只改现有说明

[运行时](../../../scion/observation/code_judgment.py)说明有用的限制或待查问题可只写一句 why，旧公开笔记仍可用，主机不会重复发布。新增信息可用 evidence_refs 引用已有材料。引用不会触发自动读取。按 06 第 26 轮的原工具及同一条目上限对照，仅本项可选说明从 329 变为 320 字节，工具字段说明从 68 变为 56 字节，合计少 21 个 UTF-8 字节。没有推算整个请求或模型费用。

普通轮、终选及仅材料模式均核过白名单。reason 仍必填且只供审计，公开对象可省，选择时只必填 why。正式目标模式仍可另写普通笔记。同轮选项保持禁用。无效引用、非法结构、权限、限额、落盘失败、关闭失败、veto 和 ready 沿用原回归。

## F03 两题新脚本

[测试](test_publication.py)在配送和装载各用五个独立 campaign，实际走 H、C、P4 及新分支 H。下表按单题列示。C 公开动作数包含先前普通笔记。后继实收件数只计本 C 笔记，不含 H 自己的解释及结案。

|选择|C 公开动作|其中放弃轮|后继实收|同轮判断能否单独配对|
|---|---:|---:|---:|---|
|仅私有理由|0|0|0|无来源|
|已写普通笔记，直接放弃|1|0|1|无同轮来源|
|仅公开 why|1|1|1|可|
|另写增量并引用普通笔记|2|1|2|可，两侧均保留普通笔记|
|同轮重复普通笔记原文|2|1|2|已公开，拒配|

C 后继只能按新索引逐件读取。测试核对 C 实际计费、旧地址、依赖重映射、完整回读的先后、私有哨兵隔离及新 H 笔记和结案的闭库依赖。可配对时另生成两份临时库，仅可见侧保留同轮新增项。拒配不影响作者原件留存。逐字去重无法判断语义重合。

## F04 已有公开材料及脚本对照

对[两题原脚本闭库](../p6_note_reception/README.md#两题工程对照)同时用原回放检查和本轮选择器的 verify_import 复核。两侧各实收 10 份共同材料。可见侧第 12 轮收到 C 判断并写出解释，第 13 轮选择结案。隐藏侧第 11 轮写出解释，第 12 轮结案。配送两侧实收 4510 / 4071 字节，装载 5708 / 5303 字节。两侧都能据共同实测限制主张。额外读到一份判断不能说明行动变好。复核未执行材料里的代码。

[原反例](../p6_note_reception/test_reception.py)覆盖缺件、漏页、迟读、错引用、隐侧污染和没有后续行动等。另在两题内存副本中调换解释与结案，均被拒绝。以收到原件、解释适用性和后续实际行动分别核验。真实研究中的行动归因仍须按原标准独立评审。

## 复算与留存

[关联回归](/home/clawd/research/scion-experiments/v05-p6-publication-offline-20261227/regression-01.log) 156 项通过。补强后继闭库断言并加入两项时序反例后，[专项复跑](/home/clawd/research/scion-experiments/v05-p6-publication-offline-20261227/choices-05.log) 14 项通过，两组有重叠。首次脚本搭建漏开材料权限，配置按预期拒绝。补强时一次把 H 结案也计入一般笔记，修正后单独核验其依赖。保留[两次失败日志及中间结果](/home/clawd/research/scion-experiments/v05-p6-publication-offline-20261227)，四次脚本临时目录已归档到同目录 choices-01-04.tar.zst 并逐项比较。所有故障注入都作用于临时副本或内存。

在仓库根复算。需要列名的本机留存。缺失时不能按零计数。

```bash
E=scion/experiments/v0.5
S=scion/scion/tests
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$E:scion:."
export SCION_RECEPTION_RECORDS=/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/run-02
"$PY" -B -m p6_publication_offline.recheck
"$PY" -B -m pytest -q -p no:cacheprovider -o addopts= \
  "$S/test_code_judgment.py" "$S/test_controlled_inquiry.py" "$S/test_controlled_inquiry_outer.py" \
  "$E/p6_falsification_live/test_pair.py" "$E/p6_note_reception" "$E/p6_publication_offline"
```
