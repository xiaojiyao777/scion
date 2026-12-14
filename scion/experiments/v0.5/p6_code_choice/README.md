# P6 代码决定的离线复核

2026-12-14 北京时间 · [D1–D6 设计](../../../docs/planning/v0.5/v05-p6-code-choice-design-20261214.md) · [结果和局限](../../../docs/experiments/v0.5/v05-p6-code-choice-offline-20261214.md) · [原批复核入口](../p6_handoff/README.md)

## 复算

从仓库根运行。需要原四槽的源码、原始请求、执行目录、过程评审包与正式记录，还需要两题演练的现存目录和所引用的前序材料。保留原件路径。下面的 `check` 不生成提案、不启动求解或正式评价。D1–D3 依赖原批环境解析原件，D4 和 D5 依赖这次的工作树。两份独立核算摘要在缺失时可以首次写入新的离线目录，已有摘要须一致。

~~~bash
export PYTHONPATH=scion:. PYTHONDONTWRITEBYTECODE=1
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_code_choice
U=/home/clawd/research/scion-experiments/v05-p6-handoff-sol62-20261214
PYTHONPATH="$U/source/scion:$U/source:$PWD/scion:$PWD" "$PY" "$D/retrospective.py" check
"$PY" "$D/exercise.py" check
"$PY" "$D/replay.py" check
~~~

|核对|读什么|核对到哪一步|
|---|---|---|
|[D1–D3](retrospective.py)|[逐槽摘要][prior]、原评审包|重建原包，对决定之前同会话实收的字节取并集。核对原树、改动、交付修订、求解条件和可作用范围。限于原四槽各一 H 和一 C 的布局|
|[D4](exercise.md)|[演练原件][demo]|原生 CLI 脚本既有结果。包括正当交接、拒读、实测和下一 H 读回。`run` 是一次性的起动入口，已执行并封存|
|[D5](replay.py)|[复放摘要][prompt]|核对四种配置的提示、系统块、结构化上下文、工具名和输入 schema。保留原 C 提示前缀，终选只设合成对照|
|[D6](../../../scion/tests/test_code_choice.py)|合成动作和临时 campaign|授权、拒绝、动作上限、终选、veto、即时提交、主动放弃以及全局终止|

## 测试

新用例可单独运行，首次测试失败和修正详见[报告](../../../docs/experiments/v0.5/v05-p6-code-choice-offline-20261214.md)。关联回归包括真实问题的临时本地测试夹具。下面两组不重叠。

~~~bash
T=scion/scion/tests
"$PY" -m pytest -q -p no:cacheprovider -o addopts= "$D" "$T/test_code_choice.py"
"$PY" -m pytest -q -p no:cacheprovider -o addopts= \
  "$T"/test_{public_research_sessions,research_investigation,research_continuity,linked_research_notes,development_test_materials,development_source_materials,public_research_outer,public_observation_contracts,p6_shared_proxy}.py \
  "$T"/unit/proposal/test_{code_research_session,hypothesis_research_session}.py \
  "$T"/unit/core/test_{proposal_pipeline,proposal_pipeline_direct_attempt_transitions,research_rejection_run_validity}.py
~~~

[prior]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/retrospective.json
[demo]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/exercise/passed.json
[prompt]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/replay.json
