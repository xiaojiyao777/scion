# P6 新订单与 H/C 实测的只读复核

2026-12-14 的单批已终态。[设计](../../../docs/planning/v0.5/v05-p6-handoff-design-20261214.md) · [预注册](../../../docs/experiments/v0.5/v05-p6-handoff-preregistration-20261214.md) · [结果和双评](../../../docs/experiments/v0.5/v05-p6-handoff-postrun-20261214.md)

以下命令在原主机从仓库根执行，需要[本批完整外部原件](/home/clawd/research/scion-experiments/v05-p6-handoff-sol62-20261214)、[离线根目录](/home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214)和 B 的两份自然作者证据。不会发模型请求或执行研究者的脚本。第三步以临时目录复算评审包，与原包逐字对照。首次生成的检查件以独占写入保存，复算时校对既有文件。

~~~bash
set -eu
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_handoff
U=/home/clawd/research/scion-experiments/v05-p6-handoff-sol62-20261214
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$U/source/scion:$U/source:$PWD/scion:$PWD"
"$PY" -m pytest -q -o addopts= -p no:cacheprovider "$D"
"$PY" "$D/formal_audit.py" check
"$PY" "$D/evidence.py" export
"$PY" "$D/outcomes.py" check
~~~

- [配送单选择](cv.md)和[装载单选择](wh.md)、[脚本 H/C](hc.md)与实跑分开。测前副本和事后复算细节见各页。四个测前题目文件含 32 项 Ruff 提示，保留测前字节。
- [formal_audit.py](formal_audit.py) 复核原生步骤、正式配对、候选工作区、P4 副本、导出的修订号和实际筛选投影。候选缓存只接受从对应源码在内存逐字重现的部分。首检异常保留。
- [measurements.py](measurements.py) 复核请求、输入、求解器、配置、检查、修改和时序。[evidence.py](evidence.py) 按每个会话的请求复原实际新增反馈，分开质量包和过程包。T 编号对应请求顺序，`arrived` 是已送入请求的数据。`evaluator_files` 是评测侧的执行记录。仅送达状态不能证明收到数值。复核包中的正式信息只在第二阶段可见。导出针对本批已经核定的每槽一次 attempt，不适用于多次尝试。
- [outcomes.py](outcomes.py) 复核启动时配置、额外字节码、调用、token、公开执行和两层筛选结果。开跑前的 `dispatch.py audit` 要求目录与干净源码完全相同，在运行后仍会拒绝新增缓存。保留缓存和原始失败。
- [双评标准](rubric.md)在开跑前保存。第一阶段两份初评完成并保留后才向同两位独立评审发放过程包。两人都未参与选题、方案或正式技术审计。只读校验不能重建一份新的独立判断。未将任何脚本或离线判分接入研究运行时。
