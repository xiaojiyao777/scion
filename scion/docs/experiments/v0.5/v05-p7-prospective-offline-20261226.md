# P7 前瞻抽样的合成证据核对

2026-12-26 北京时间 · [设计与验收](../../../design/v0.5/v0.5-p7-prospective-isolation.md) · [只读审计](../../../tools/p7_prospective_isolation.py) · [实例重放与等价核对](../../../tools/p7_synthetic_cases.py) · [构造用例](../../../scion/tests/test_p7_prospective_isolation.py)

**合成验收 66 项、公开分析隔离实测 1 项、原 P7 回归 100 项全部通过。** 本次仅用测试临时目录中的合成输入。没有打开真实私有确认面板、发起研究或确认、调用 provider 或启动求解器。[第三批复核](../../../experiments/v0.5/p7_renewal_audit/postrun.md)记录的首批 268 条路径仍缺证。4、10、11、12 槽维持 `unverified` 和 `not_run`，5、6 未补位，E4 和原始 B0 的独立收益仍待检验。

## 两种结论的差别

正例有五个分配位置。两项有预留和提名，一项有提名但无预留，另有一项未运行和一项无候选。每题各一个 frozen 和一个 retained 位置。工具核对 2 次历史使用、5 次计划可见、5 次实际使用、20 条模拟访问探针记录。全历史列为 `recorded_cases_disjoint`，前瞻列为 `recorded_draw_consistent`。

在第二个例子中，历史终态和测前清单均指向同一路径的两次使用，两次都发生在本研究之前，两个时点的字节均缺失。工具保留 1 个缺失路径、2 次缺失使用。全历史列变为 `unverified`，前瞻列仍可一致。若当前实际使用再次引用该来源、少报任一次使用或无法证明原事件已经结束，前瞻列也不能通过。若另一题的未启动槽仍可读到等价实例，已知冲突和旧缺口同时报告，整组阻断。

## 复算

在仓库根目录执行。首个测试同时通过 Python 接口和 CLI 核对正例，检查输入目录前后逐文件字节相同，标准输出仅有汇总 JSON。

```bash
set -eu
export PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/scion/tests/test_p7_prospective_isolation.py
"$PY" -B -m pytest -q -s -o addopts= -p no:cacheprovider scion/scion/tests/test_p7_public_isolation_probe.py
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider scion/scion/tests/test_p7_confirmation_audit.py
```

|设计用例|通过数|核验内容|
|---|---:|---|
|I1|1|两题全过程合成重放、只读及公开输出|
|I2|7|旧缺口逐次记账、原件后来出现、遗漏、时序和跨期导入|
|I3|19|同来源、同字节、改名等价、两块复用、侧别缺证、源码字面量、未列目录项|
|I4|8|全分配、替补、两侧依赖变化、未声明树、锁定与预算|
|I5|14|提前抽取、预置种子、重复、多抽、截断、调序、重放差异和双侧路径|
|I6|17|测前和封板后权限、提前披露、异常 JSON、路径逃逸、链接和可写原件|

收紧历史清单比对后，有一次合并回归得到 157 通过、1 失败。原“同来源”用例只改了历史终态的来源，已先被测前清单不一致拦截，没能单独测试来源碰撞。改用本期真实使用位置的模拟来源做该变更后，命中 `case_source_overlap`。保留对历史终态与测前清单的完整比对。

独立旁审提出的三个边界问题另加 8 个反例，修正前 7 例误报前瞻一致，1 例在 Warehouse 金额上限为数组时抛出异常。修正后，研究树和锁定副本中相同的 Python 字符串、字节常量所含 JSON 均可检出。即使旧记录有缺口，也同时给出内容冲突。证据根、历史目录和锁定目录出现额外抽样文件或面板均阻断。错误类型的金额上限按 `unsupported_case` 记未验证。最终 8 个反例全部通过，计入上表。

## I7 公开分析子进程的局部实测

[隔离探针](../../../scion/tests/test_p7_public_isolation_probe.py)使用真实 [ObservationSandbox](../../../scion/observation/sandbox.py) 的 analysis 模式和原 bootstrap、wire。临时目录里只有测试代码、公开对照和评测输入与结果的无敏感哨兵。测前与模拟封板后分别启动一个独立子进程，两个进程均正常进入并以 0 退出。第二次更换哨兵内容并将文件置为只读。每次进程内均能通过临时符号链接读到本次公开对照。评测侧宿主测试进程在每次探测前后均可读回两份哨兵，字节未变。

|时点|公开对照读成功|列评测目录被拒|已知路径读被拒|通过别名读被拒|写入被拒|
|---|---:|---:|---:|---:|---:|
|测前|1/1|2/2|2/2|2/2|2/2|
|模拟封板后|1/1|2/2|2/2|2/2|2/2|

16 次拒绝均为 `ENOENT`，即评测目录在该进程内不可见。I7 的实测与 I6 的模拟记录分开。I7 使用最小临时挂载，不经过项目正式数据装配，不涉及真实 H/C、主体、checker、真实私有面板或披露过程。宿主测试进程只扮演评测侧，未验证评测账户权限。此结果不能证明实际全链隔离。

## 合成接口与限制

`audit(root)` 或 `python -B scion/tools/p7_prospective_isolation.py BUNDLE` 只读 `p7-synthetic-v1` 目录。精确结构见测试中 `bundle`。CLI 退出码 0 仅代表前瞻列的合成记录一致，1 表示未验证或冲突。所有结果固定 `admission=false`、`effect=untested`。工具不输出路径、种子、源码、逐例指标或原始错误正文。

- `plan.json` 和 `lock/plan.json` 逐字节比较。按 `events.json`、`terminal.json` 与 `lock/comparisons.json` 核对全分配处置、比较次数预算和顺序，对照 `research/` 和 `lock/` 下同槽两侧的普通完整文件。这里只演练原始同槽起点，真实提名、原生 promotion 与完整运行预算仍由[原 P7 工具](../../../tools/p7_confirmation_audit.py)另核。
- `random-source.json` 指向一次 `draw/input.bin`。每个固定位置取 16 字节大端整数作为**生成**种子，按预先列出的题别、模板和位置重放仓库内生成器，对照 `panel/` 全部文件以及 `panel.json` 两侧引用。测试随机输入是确定的模拟值。工具能发现提交的抽样记录和文件不一致，无法据此证明真正的外部随机性或排除私下试抽。没有运行可行性检查和正式求解 seed 网格。
- `history/terminal.json` 与测前逐次使用相等，`exposures.json` 逐条关联 `inputs/` 和 `observed/`。仅有明确历史缺口可用空引用。核对全部原件、来源及可识别的静态源码实例。CVRP 限整数距离的坐标格式，按带需求的距离特征保守排除，可能多排。Warehouse 限合成 phase 1 字段，保留包装和锁单组内关系。不保证发现任意嵌入、程序动态派生或未经记录的等价实例。
- `access.json` 包含研究侧列目录、读取、别名、写入和评测者正向读取的模拟进程记录。这里只检查固定时段内的角色、资源、操作和返回码。没有在真实研究与评测权限下进行操作系统隔离演练，不能证明日志完整或真实面板保密。真实研究仍须事先冻结独立数据来源、规则和授权，现场核查权限，记录执行直至整批披露的访问及全部未执行处置。
