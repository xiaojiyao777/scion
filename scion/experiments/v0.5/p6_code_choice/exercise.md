# D4 同单基线交接与提前放弃

2026-12-14 北京时间，开发线 `e7d4ac6f` 上的 [C 证据与选择设计](../../../docs/planning/v0.5/v05-p6-code-choice-design-20261214.md)及相应开发改动。[测前计划和脚本][root] · [原生 CLI 演练](exercise.py) · [结果][result]

## 执行约束

从[上一批](../../../docs/experiments/v0.5/v05-p6-handoff-postrun-20261214.md)两题有库槽取公开订单、题面、公开输入地址和起始算法，以各自全新目录运行。只在研究选择接口注入固定动作，拦截真实生成、开发测试、验证和正式评价入口。实际导出 H、执行 H Contract、准备草稿、隔离求解、检查和发布材料。启用 O、M、分组、关联笔记、`code_evidence_guidance` 和 `early_code_abandon`。investigation 正式上限 1，每槽再收窄到最多 3 次主体和 3 次检查。两题合计上限为 8 次主体和 8 次检查，两类各留两次未用。

H 只选择本次观察的 `public_request.json`、`public.json` 和 `checker.result`。T005–007 请求读取交接后的独立副本，T006–008 逐字收到全部内容。从请求复核本单地址、seed 和求解参数，从公开记录核对同次观察、完整性与状态，从检查结果核对可行性、一致性与重算目标。C 可以看到观察的依赖地址，不能凭地址取得未授权内容。每题 T008–012 有意猜测原三件的旧地址、未选的 `subject.result` 和一份旧库笔记，五次均按 `REF_NOT_VISIBLE` 拒绝。外部核算另查实际输入、执行树、registry、runner、交付解、检查器入参和进程限额。没有把这些私有核验件提供给 C。

## 实际结果

T015 运行 C 的 base，T017 收到重算目标并调用 revise，T018 确认第 1 版并运行该版，T020 收到其目标。公开基线与草稿采用同单、同一份算法配置、seed 29 和相同求解参数。晴浦求解预算为 0.25 秒，滨澜为 2 秒及 150 轮。进程时间含隔离启动，与算法参数分开。

|公开单|交接三件字节|H current|C base|C draft r1|三次主体进程墙钟秒|
|---|---:|---|---|---|---|
|[晴浦配送][cv]|1159|774|774|834|0.501 / 0.499 / 0.524|
|[滨澜][wh]|1152|(2,8400)|(2,8400)|(2,8400)|0.440 / 0.572 / 0.494|

晴浦零车队超限，交换两项移除操作的顺序后总距离增加 60。滨澜按小类分车再比成本，优先重装大托数订单后持平。均采用[已有脚本修改](../p6_handoff/hc_check.py)，没有执行上批模型候选。

两题均在 T020 写下三份结果、版本、局部方向与适用范围，在 T021 即 C 第 17/64 轮以 `action=abandon` 放弃。该轮派发前尚余 48 轮。第一步原生处置为 `CODE_RESEARCH_ABANDONED`，未请求最终选择、未导出补丁。T022 新 H 请求重读已发布的 C 笔记，T023 收到全文后写下引用该笔记的新记录，T024 独立结束，第二步为 `RESEARCH_CONCLUDED`。两槽各 24 个脚本回合。共 6 次公开求解和 6 次独立检查，全部有效。真实模型派发、分析脚本、开发测试、正式阶段及补跑均为零。脚本固定选择与停止，只证明该路径可达，不计自主行动或实验收益。

从仓库根只读复算，依赖上述外部原件和上一批公开数据。

~~~bash
export PYTHONPATH=scion:. PYTHONDONTWRITEBYTECODE=1
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_code_choice
"$PY" "$D/exercise.py" check
"$PY" -m pytest -q -p no:cacheprovider -o addopts= "$D/test_exercise.py"
~~~

[root]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/exercise
[result]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/exercise/passed.json
[cv]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/exercise/cv
[wh]: /home/clawd/research/scion-experiments/v05-p6-code-choice-offline-20261214/exercise/wh
