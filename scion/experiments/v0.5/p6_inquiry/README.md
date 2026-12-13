# P6 持续问题与材料呈现的离线核对

[事前设计](../../../docs/planning/v0.5/v05-p6-inquiry-design-20261213.md) · [结算和限制](../../../docs/experiments/v0.5/v05-p6-inquiry-offline-20261213.md) · [松岚](cv.md) · [Elara](wh.md)

这里是评测者的探针、离线回放和故障用例。探针中的算法、参数、答案和评判不交给研究 agent。两组 solver 记录已关闭。以下命令从仓库根运行，读取同一台机器上已留存的原件。不会派发模型、执行旧材料脚本或启动新的求解矩阵。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_inquiry
OUT=/home/clawd/research/scion-experiments/v05-p6-inquiry-offline-20261213
"$PY" "$D/cv_probe.py" check
"$PY" "$D/wh_probe.py" check
"$PY" "$D/replay_index.py" "$OUT/index.json" --check
"$PY" "$D/exercise_links.py" "$OUT/links" --check
```

[索引回放](replay_index.py)核对两批旧原件。新格式核查使用 `verify_prompt(trace["user_prompt"], trace["structured_context"], group_source_rows=True)`，传入实际冻结的分组选项。先验证公开投影，按列和顺序复原每个文件，再核对反馈、完整索引及实际呈现。沿用旧数据评测时保留原冻结脚本。旧工具有的要求提示中原样包含完整 JSON 数组，不能直接用它们裁定新格式是否送达。

[交接演练](exercise_links.py)的 `--check` 校验 4 个已关闭的脚本会话和 31 份 H 快照。没有该参数时仅供在全新路径中进行本地 mock 演练。它用此前已关闭的 01、04 公开库，启用 M、关闭 O、禁止生成和正式提交。动作由测试编写者提供。两次导入后按依赖进行回读，检查相同本地名的不同输入、旧实测、原请求、checker 和配置原件。快照含实际用户提示与未分组结构。脚本未证明模型会作相同选择。

## 可选配置

在原有合法的 `--public-research` JSON 中保留完整预算和 O/M 选项。M 开启时可分别加入 `"link_research_notes": true` 或 `"group_source_rows": true`。二者默认关闭。只打开后者不增加动作。只打开前者时 H 的 note 可选填 `evidence_refs`，使用此刻可见的完整引用。普通笔记仍然合法。

查证时以这条笔记当前的 `dependencies` 找关联条目，在各自的作用域内核对原件。发布或导入会重映射索引中的引用，正文中的路径保持原字节。不能跳过中间条目的 `missing_dependencies`。链接不表明作者读过材料，也不授予 C 更多文件或执行权限。

## 回归

以下测试使用合成数据和本地测试夹具。第二组取消默认标记过滤，含真实适配器和脚本化正式流程。测试中的基础设施停止是预期的模拟终止条件。

```bash
"$PY" -m pytest -q scion/experiments/v0.5/p6_continuation "$D" scion/scion/tests/test_linked_research_notes.py
"$PY" -m pytest -q -m '' scion/scion/tests/test_{public_observation_contracts,observation_materials,observation_execution,public_research_sessions,public_research_outer,research_continuity,research_investigation,development_test_materials,development_source_materials,p6_material_reuse,p6_research_arms}.py scion/scion/tests/unit/proposal/test_{hypothesis,code}_research_session.py
```
