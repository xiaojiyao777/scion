# P6 本次订单与解释修正的离线核对

[总设计](../../../docs/planning/v0.5/v05-p6-focus-design-20261213.md) · [结果、限制与后续判据](../../../docs/experiments/v0.5/v05-p6-focus-offline-20261213.md) · [松岚](cv.md) · [Elara](wh.md)

以下命令从仓库根执行。复核依赖本机[离线原件][offline]、[上一批研究][prior]和相应自然前序，包含未公开的评测材料。只读核对模式不会调用模型、重新求解、运行历史研究脚本或更新原件。不要把这些目录加入 agent 的研究输入。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
N=scion/experiments/v0.5/p6_focus
W=/home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213
"$PY" "$N/exercise_focus.py" check "$W/binding"
"$PY" "$N/note_visibility.py" --check
"$PY" "$N/cv_focus.py" check
"$PY" "$N/wh_focus.py" check
```

- [exercise_focus.py](exercise_focus.py) 在检查模式中依次读八次调查的 `steps`、公开工作区及终态，以同一策略从当时实际收到的字节重建动作和测量。对照 `binding/results.json`。首次演练用原生 CLI 屏蔽真实生成。两臂均用同一套预设分支。控制器允许每次观察最多 15 秒墙钟、10 秒 CPU，实发请求限 10 秒墙钟、7 秒 CPU。准备预留 2 秒墙钟，求解限 5 秒墙钟和 5 秒 CPU，checker 限 3 秒墙钟和 2 秒 CPU。正式评价与候选均不可用。
- [focus.py](focus.py) 核实题面和两个渲染位置、材料内容、来源、实参、实际执行与检查结果。对照[执行时副本][program]，现版加强了工作区逐文件和资源核对。未重跑原件或调整组别。两题探针源程序、分叉和后续追加核对见各题记录。
- [note_visibility.py](note_visibility.py) 依据上一批终态及生成轨迹复核六个 H 的本人笔记，比较 `note-visibility.json`。复核增加了对逐轮题面、反馈历史、回读请求区间及计量行的检查。它不裁决整条研究链的语义或笔记对行为的因果作用。
- 离线留存共约 260 MiB。仓库只留程序、反例和结算。另做的工程回归使用临时工作区，不计入算法对照。

## 回归

专项 40 项通过。包含专项的联合回归 270 项通过。覆盖题面遗漏与替换、同名异值、同值异来源、重复键、截断回读、跨 H 误认正文送达、缺文件、未启动、错解检查及两题的测量反例。

```bash
"$PY" -m pytest -q -p no:cacheprovider "$N" scion/experiments/v0.5/p6_pursuit \
  scion/experiments/v0.5/p6_inquiry/{test_cv_probe.py,test_wh_probe.py} \
  scion/scion/tests/{test_linked_research_notes,test_research_investigation,test_public_research_sessions,test_research_continuity}.py
```

[offline]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213
[program]: /home/clawd/research/scion-experiments/v05-p6-focus-offline-20261213/program
[prior]: /home/clawd/research/scion-experiments/v05-p6-pursuit-sol62-20261213
