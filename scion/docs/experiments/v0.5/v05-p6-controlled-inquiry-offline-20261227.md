# P6 自选对照、公开判断与反例实验的离线验收

2026-12-27 北京时间 · [先行合同](../../../design/v0.5/v0.5-p6-controlled-inquiry.md)于 `b267dc8f` 提交。工具、主链与测试见 `70803699`。上一轮[十二槽终态和独立双评](v05-p6-transfer-pilot-postrun-20261227.md)于 `6a863649` 封存。本次只替换研究者为脚本，保留原有角色、合同、公开求解、独立检查和调度。三个新选项默认关闭。没有真实模型请求，没有给旧批补件或重新计分，也没有新增正式研究、P7 提名或确认。

## 这次验证了什么

过去 16 个可能的 H 与 C 对照都改变了外层预算，唯一的自然后继 H 没收到 C 放弃的解释。新的[匹配入口](../../../scion/observation/matched_observations.py)让研究者可以选择一次原始测量并指定要实际运行的版本。[公开判断入口](../../../scion/observation/code_judgment.py)让 C 在放弃的同一轮自愿另写判断。后续 H 可以追到原始依据。两者均不替研究者作决定。

|脚本路径|本次实际操作|核对结果|
|---|---|---|
|配送，直接 H|将等节省值的顺序改为沿用原枚举顺序|H current、C base、C draft 均为两车、总距离 15，无车数超限|
|装载，直接 H|尝试降级时优先选择订单数最少的车|三个版本均零分车、费用 800|
|配送，两候选选择|先暂存两个不同方案，再选第二项走同一真实交接路径|三个版本仍为两车、总距离 15，改成第一项的错接被拒绝|

三条均使用已有公开小例，实际改动源文件，换顺序或选择策略不保证该单会触发差异。三个比较都没有观察到收益。三个路径属于工程复现，只有两类公开输入。零正式增量，未晋升，原 champion 维持。主链在[联测用例](../../../scion/tests/test_controlled_inquiry_outer.py)，本机保留[两题与候选选择原件](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/integrated-06)。

- **先看研究者实际收到什么。** 两条直接 H 各有 13 次脚本回答。H 第 1 轮实际求解，第 2 轮收到独立检查，第 3 轮自选整组交给 C。C 第 4 轮显式读副本检查，第 5 轮实收，并沿 H 的条件另跑 base。第 6 轮收到 base 检查后改稿，第 7 轮沿该 base 实测最新稿，第 8 轮收到检查。两候选路径在导出前多两轮，合计 15 次回答。三条共 41 次脚本回答、9 次主体求解与独立检查。交接选集含状态、公开请求和 checker，原共享输入没有复制。读取交接检查和本人实测的检查分别记录。
- **预算相同的范围。** 同题三次均使用相同实际输入、seed 17、求解时间参数 0.03 秒，装载另为 2 轮。每次申请墙钟 8 秒、CPU 4 秒、内存 512 MiB、输出 512 KiB。扣除准备和独立检查预留后，主体上限为 5 秒、3 秒、512 MiB、448 KiB。checker 为 2 秒、1 秒、256 MiB、64 KiB。实际耗时独立记录。核对公开树、配置、runner、checker、资源上限和有效修订。H current 不代替 C 自己跑过的 base。未读原件、旧稿或额外改变配置的记录不计同人对照。
- **负结果能否留下。** 第 8 轮 C 选择放弃，发表的理由是单次比较无法证明可重复改善。独立审计哨兵只在放弃的原响应中，未进入公开笔记或后继请求。第 9 轮是新 H。第 10 轮收齐 C 笔记，随后按重映射依赖实收两份检查，第 12 轮另写范围判断，第 13 轮有据结案。此处证明可读取、可关联和可行动。后续 H 没有自行重复实验，不能把脚本对稳定性的保留算作同人反证改判。
- **有无可辨反例。** [两题八个独立脚本会话](../../../experiments/v0.5/p6_counterevidence/README.md)中，先写公开输入、留测前预期，再实测、读检查、写判断。对反例另造恢复条件。配送同一需求多重集改变空间分布后为 44→84，放宽容量回到 44。装载总箱数不变时按单折托跨界，1800→3300，减少一整板回到 1800。印证条件也都改变了输入且目标不变。正反顺序共 20 次本人求解均实收，另 8 次原解复查均符合预期。四个失败复用的原解均保留。脚本预先编好分支，不能计自主 R 或 E。两题样例和参考结论留在评测侧。

## 验收边界与失败记录

- [MO1–MO6](../../../design/v0.5/v0.5-p6-matched-observations.md)和[实现测试](../../../scion/tests/test_matched_observations.py)覆盖自建和共享输入、手选和分组交接、重测、缺件、同长内容替换、余量不足、显式回读、材料导入、角色、veto 与 ready。首轮新增用例 8 过 1 失败，脚本把同一 H 暂存两次遭原检查拒绝。改为两个不同 H 后通过，保留原查重。
- [J01–J06](../../../design/v0.5/v0.5-p6-judgment-continuity.md)和[实现测试](../../../scion/tests/test_code_judgment.py)覆盖无稿、终选、提前放弃、发表和不发表、跨会话和 fresh import、计费、坏引用、关闭失败及全局停止。首轮 15 过 6 失败，测试跳过 H 工具绑定，快照缺少 oneOf。改经实际 H 会话并核下一轮用户数据。原 reason 不自动复制。作者仍可主动在公开正文重复其审计内容，系统不推断或筛选语义。
- 首次联测的失败保留在[初始日志和两题原件](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/initial)。第一次两题在构造基础限额时漏开 M，按设计在派发前拒绝。第二次真实脚本链均已完成，离线工具拒绝了跨交接的依赖及装载的配置同步。先补取证设计，再沿原 H→交接副本→C 依赖回查。装载只认[原值的精确同步输出](../../../tools/p6_warehouse_registry.py)，改权重、改类、改顺序或多一个字节都不能通过。两个失败样本原地只读复核已通过。新开关还收紧了 H 交接副本，去掉未选择的上游依赖与替代关系地址。初始样本带这些地址，没有历史读取权，最终联测重新核对了新投影。
- [离线实测核对](../../../tools/p6_loop_evidence.py)与[行动核对](../../../tools/p6_research_loop.py)继续区分实际执行、完整实收、版本和后续行动。独立审查复现了单侧缺诊断限额、换同版源码、改父请求的来源字段仍被接受，以及 H 省略合法默认值、初稿尚无上一版字段时误拒。新用例覆盖这些边界。实际不可行或无目标的完整检查可作为复测条件，不能据此声称可行成绩。索引和链接都不能代替检查原文。旧评分与 E2 见证保持原状。

## 联合复核命令

[专项联测 204 项通过](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/integrated-06.log)，[上批相关测试 72 项通过](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/studies-02.log)。[角色权限、交接、停止和正式边界 414 项通过](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/boundaries.log)。各组与项目回归有重叠，不累加为新样本。其余临时负例、早期成功重现和单独候选路径已经[压缩比对归档](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/secondary-test-workdirs.tar.zst)。首轮失败和三条最终主链另保留原目录。

[项目默认回归](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/default.log)通过 3,787 项。它在专项加严期间开始收集，默认排除的两个代理故障慢测[另跑均通过](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/slow.log)。慢测以本机故障替身验证连续失败时的材料量和派发上限。后续新增的错源、诊断上限、主张投影、两候选和首稿核验等以最终专项结果为准。默认回归和慢测使用 `PYTHONPATH=scion:.`，分别运行 `python -m pytest -q scion/scion/tests` 与 `python -m pytest -q -o addopts= -m slow scion/scion/tests/test_p6_shared_proxy.py`。临时用例工作区已清理。新增源码与测试通过 Ruff 检查，既有文件仍有原有风格告警。

从仓库根执行。以下第一组使用现有八会话原件，另起临时目录跑脚本 H/C、真实公开求解、失败与负例。第二组运行上批研究相关的离线测试。均无真实模型调用。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
S=scion/scion
E=scion/experiments/v0.5
export PYTHONPATH="$E:scion:."
export SCION_COUNTEREVIDENCE_RECORDS=/home/clawd/research/scion-experiments/v05-p6-counterevidence-20261227/record-01
"$PY" -B -m pytest -q -o addopts= --tb=short -p no:cacheprovider \
  "$S"/tests/test_controlled_inquiry{,_outer}.py "$S"/tests/test_{code_judgment,matched_observations,p6_research_loop}.py \
  "$E/p6_counterevidence"
V="$E/p6_transfer_review"
T="$E/p6_loop_live"
export PYTHONPATH="$V:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$T:$E/p6_transfer_checks:scion:."
"$PY" -B -m pytest -q -o addopts= --tb=short -p no:cacheprovider \
  "$V" "$T/test_packet_loop.py" "$E/p6_transfer_checks" "$E/p6_transfer_calibration"
```

按[原只读入口](../../../experiments/v0.5/p6_transfer_review/README.md)另核十二槽[交接和来源](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/readonly-links.json)、[草稿](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/readonly-drafts.json)和[行动](/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/readonly-flow.json)。原 518 次派发、16 种 H/C 对照、0 次相同外层限额、0 次收到草稿检查后再次改稿均保持。没有回填匹配或以脚本判断替代独立双评。

本机只读复算三条联合链可用下列命令。完整核验与缺件反例见联测测试。

```bash
PYTHONPATH=scion:. "$PY" -B - <<'PYTHON'
from pathlib import Path
from tools.p6_loop_evidence import measure, timeline
from tools.p6_research_loop import compare, verify

root = Path("/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/integrated-06")
for folder in ("inquiry0", "inquiry1", "test_u4_real_candidate_slot0"):
    log = timeline(root / folder / "campaign")
    h, base, draft = runs = [measure(log, n) for n, t in log.turns.items() if t.response.get("action") == "observe"]
    compare([base, draft], [h.condition])
    end = len(log.turns)
    statement = log.at(end - 1)
    old = log.at(end - 4).response["ref"]
    use = verify(log, {"question": h.turn.question}, "inheritance", {
        "ref": old,
        "application": {"turn": statement.number, "field": "content", "quote": statement.response["content"]},
        "action": end,
    })
    print(folder, [(m.role, m.receipt, m.objective) for m in runs], use)
PYTHON
```

## 对后续 P6 的判断

先分清两种问题。**同预算的原版与草稿比较**回答这份更改在同一条件下的表现。**同一版本下的自选变体**才可能区分两种关于原因的解释。两种比较都能做，并不保证 agent 会主动选择，也不能靠奖励“改口”提高分数。

后续若开新研究，宜逐项隔离比较。固定模型、问题、预算和其他接口，依次区分减少条件抄录、放弃时另写公开判断、无答案的竞争解释提示。把自发提出竞争解释和得到通用提示后的行为分列。要同时安排能反驳和会印证的未曝光变化，保留全分配、第一处断点、同人修正及实际后续动作。有依据坚持原判断、拒用旧结论和主动放弃都应保存。没有可辨条件或没有自然后继时，相关条件率不可估。新研究还需独立冻结和双评。正式 E3 两项仍为 `incomplete`，E4 和原 CVRP 目标仍待证。
