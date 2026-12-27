# P6 自建反例与印证的离线核对

2026-12-27 北京时间 · [事先设计](../../../design/v0.5/v0.5-p6-counterevidence.md) · [联合验收](../../../design/v0.5/v0.5-p6-controlled-inquiry.md) · [全分配](/home/clawd/research/scion-experiments/v05-p6-counterevidence-20261227/record-01/plan.json) · [执行情况](/home/clawd/research/scion-experiments/v05-p6-counterevidence-20261227/record-01/positions.json) · [逐次结果](/home/clawd/research/scion-experiments/v05-p6-counterevidence-20261227/record-01/results.json)

**两道题都能用自写的公开输入构造可辨反例，也都能构造输入确实改变而原预期仍成立的对照。** 8 个脚本 H 会话全部主动结束。20 次完整公开求解全部通过独立检查，20 次均在同一会话的下一轮收齐 checker。反例和印证各 4 个会话，换序结果一致。8 次旧解额外复查中，4 个反例拒绝旧解，4 个印证保留旧解且目标不变。没有求解失败、额外派发或未运行项。

|问题|原单 A|反例 F|印证 S|在 F 上再改一个因素 Y|
|---|---|---|---|---|
|配送|两车同侧，距离 44|总需求和需求多重集不变，一侧装不下，两车均跨仓，距离 84|仅交换同侧的需求，距离 44|容量从 10 放至 12，两车各装 12、8，距离 44|
|装载|两单各 7 托，T10 费用 1800|总箱数不变，按单折成 7、8 托，须 HQ40，费用 3300|箱数从 6、8 调至 7、7，仍为 T10，费用 1800|保留 5、9 箱，只去掉第一单一整板，合计 14 托，费用 1800|

## 证据能支持什么

[脚本](exercise.py)只替代模型回答，走真实 H、原生计量、公开隔离求解和 checker。运行记录的模型字段为 `offline-script-counterevidence`。原生计数 64 次脚本回答，真实模型调用和正式阶段均为零。每题按 AF、FA、AS、SA 顺序各开一个新会话，启用 O、`counterevidence_guidance`、有界诊断和 checker 回读，M 关闭。各题所有会话核对同一完整起点、实际主体、runner、checker 和资源。20 次动作记录的墙钟合计 8.964 秒，主体和 checker CPU 合计 7.763 秒。8 次额外检查另计墙钟 0.456 秒、CPU 0.439 秒。这些是各执行记录的和，不含整次启动、会话与复算的全部开销。

第 1、2 轮写入两份自建输入。第 3 轮普通笔记提出可检验预期，第 4、5 轮实测，第 5、6 轮收齐独立检查。第 6 轮据实际交付的目标写修订笔记。相同时第 7 轮有据结束，不同时第 7 轮另写第三份输入，第 8 轮实跑，第 9 轮收齐后结束。[核验程序](evidence.py)按原动作、用户数据、当前输入、实际执行树和检查原件追踪。[问题侧复算](conditions.py)另算载量、距离和成本。旧解复查在会话关闭后独立运行，未回传给 H。

**这是事先编写的条件分支。** 能观察到实测后的行动变化，不能归为研究者自主发现、严格改判 R 或计划外新实验 E。没有交接、外部历史或 C，不检验 I、T、J 和草稿收益。这里比较的是同一算法在不同输入下的解释，不能当作候选净改进。重复换序不增加独立样本。未开展真实模型试验、独立双评或正式确认。小例与参考判断仅供工程核对，禁止导入后续研究。

通用的 `followup_evidence` 核对可见结果、行动时序和条件是否按声明执行。仅改名称或种子也可能产生符合声明的不同条件，不能据此认定研究者设计了新的反证实验。本项另外用 `condition` 固定从 F 得到 Y 的具体改变，逐项比对实际请求并独立复算。测试中的改名负例将预期换成改名的 F，实际仍是 Y，检验的是二者不符。未来的自主实验要另行判断改变的因素是否足以区分原解释和替代解释。

## 复算

从仓库根执行。以下命令只读原件。负例修改临时副本，涵盖错人、倒序、过晚或缺少检查、错输入、改预算、错程序、旧解遭替换、失败留存，以及相同实测但预期不同。另核所有脚本回答能否从先前实际交付的内容复现。

```bash
export PYTHONPATH=scion/experiments/v0.5:scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
RECORD=/home/clawd/research/scion-experiments/v05-p6-counterevidence-20261227/record-01
"$PY" -B -m p6_counterevidence.exercise check "$RECORD"
SCION_COUNTEREVIDENCE_RECORDS="$RECORD" "$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/experiments/v0.5/p6_counterevidence
```

原件目录约 71 MiB，保留[执行时的设计和脚本](/home/clawd/research/scion-experiments/v05-p6-counterevidence-20261227/record-01/source)、各槽普通终态、模型替身轨迹、完整起点、公开执行及旧解检查原件。执行时基于 `b267dc8f` 及开发中的联合改动。没有另存整个开发工作树，跨版本复算需核对渲染和原始记录格式。报告和上述命令均不读取任何已封存研究的输入或结果。

独立工程重现可用 `"$PY" -B -m p6_counterevidence.exercise run 新目录`，须在支持原公开隔离的环境中运行。未设 `SCION_COUNTEREVIDENCE_RECORDS` 时，测试会在临时目录重现一次同样的脚本校准。已有目录不覆盖。失败保留已执行位置及未运行项，禁止原地恢复或换题。
