# 两题四槽 C 证据与决定的事后复算

2026-12-15 北京时间 · [预注册](../../../docs/experiments/v0.5/v05-p6-choice-preregistration-20261214.md) · [双评原件与结论](../../../docs/experiments/v0.5/v05-p6-choice-postrun-20261215.md) · [离线回读方案](../../../docs/planning/v0.5/v05-p6-choice-readback-20261215.md)

使用原主机仓库根和已结束的四槽目录。只读该批研究材料，评测输出另在 `private/review`。不运行模型、求解器、研究者脚本或 P7，不更改进行中的第三批。

~~~bash
set -eu
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_choice_review
U=/home/clawd/research/scion-experiments/v05-p6-choice-sol62-20261214
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$U/source/scion:$U/source:$PWD/scion:$PWD"
"$PY" "$D/packets.py"
"$PY" "$D/readback.py"
"$PY" "$D/tails.py" | cmp - "$U/private/review/tails.json"
"$PY" -m pytest -q -o addopts= -p no:cacheprovider "$D" scion/experiments/v0.5/p6_choice_live scion/experiments/v0.5/p6_handoff
~~~

[packets.py](packets.py)复用上批的单条测量、权限和正式核验函数。按本批分配和原生计量复原全部尝试，先临时构建再逐文件比较已存包。每个编号有独立的 T 序号，session 按 H/C 交替或重开计数。初评只给脱标签事件及外部文本，不给过程包或分配表。两份初评封存后分别给同两人每次尝试的交接、版本和正式处置，评语单存。脚本不会生成新的独立判断。

[readback.py](readback.py)复核冻结文件、令牌缺口、实传内容、所有分析的脚本和输入引用。完整回读要求同会话成功请求中的字节区间覆盖原件。原文出现与否只查连续原文和 JSON 转义串，Base64 另按读取记录核验。模拟一页以真实材料权限和实际下一请求为限，单页成本只含序列化的工具返回，不含后续轮次的累计提示。静态扫描只作事后诊断。不自动组合引用或更改动作。

[tails.py](tails.py)只适用于本批实际送筛的两版 CVRP 代码。两版的 scheduler 在初始搜索至最后一次权重更新与各自起点相同。由初始化后距离开始，按编号连续且完整的 ALNS 事件逐个采用已接受的 new_best，核对最终目标与配对差。仅在这两版实查过的代码中，之后到最终返回之间只剩新增末段可能继续改善。无累计下降不能证明未运行。单次最大改善字段不等于历次改善总和。

[test_readback.py](test_readback.py)覆盖跨会话、版本、权限、缺件、失败、字节分页、盲包及多次更新。与两批相关回归合计 113 项通过。
