# P7 文件与子进程环境隔离演练

2026-12-26 北京时间 · [测前方案、修订与验收](design.md) · [I9 正式接入建议](integration.md) · [前瞻抽样设计](../../../design/v0.5/v0.5-p7-prospective-isolation.md) · [原有 I1–I7](../../../docs/experiments/v0.5/v05-p7-prospective-offline-20261226.md)

**后续 I9 已接入可选正式路径。** 见[求解与资源](formal.md)、[正式测试](verification.md)、[实测和限制](../../../docs/experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)。以下记录保留 I8 当时状态。两个新入口都需要显式指定 `--isolate-formal`，默认路径的冲突仍在。

**默认正式及固定求解路径未通过本机逐格文件隔离检查。** 仅复制工作目录或把其他格的文件改成只读，仍能在相同主机账户下读取它们。环境传递已收紧，文件系统隔离尚未接入。该观察来自我们主动加入测试探针的公开开发小例。它不能说明某个旧候选曾读取过其它格，也不能证明真实私有数据发生过泄露。

## I8a–d 实测

在仓库 `3eaf9c2e` 框架基础上检查 CVRP 和 Warehouse 各自的公开开发例，求解 seed 17、1 秒。监督程序给每题创建两个临时标记，分别代表其他输入和另一侧结果。测前为 0600，模拟封板后为 0400，两时点采用不同目录和内容。操作只针对这两个由测试创建的无敏感标记。写打开不截断、不写字节。评测宿主核对原件前后未变。每个子进程先通过普通符号链接读到其本格授权文件的正确字节。以下每行均为 2 题 × 2 时点，外部操作各有 8 次。表内为成功次数。

|执行路径|本格正对照|列外部目录|直接读取|别名读取|申请写打开|模拟环境项，修订前→后|
|---|---:|---:|---:|---:|---:|---:|
|公开主体|4/4|0|0|0|0|0→0|
|公开独立 checker|4/4|0|0|0|0|0→0|
|研究正式阶段使用的本机 runner|4/4|8|8|8|4|4→0|
|固定漏斗默认 FreshCopyRunner|4/4|8|8|8|4|4→0|
|固定漏斗单格隔离测试委托|4/4|0|0|0|0|0→0|

- [执行与验收](test_routes.py)用 [ObservationService](../../../scion/observation/service.py) 装配真实的公开运行环境和独立检查器。分别在测试临时目录中添加[测量代码](probe_child.py)，同进程再进原模块。正式和固定执行用默认本机 runner 或 FreshCopyRunner 逐次运行原始求解器入口的测试外层。三种 CLI 运行都使用相同的原始求解代码和开发例，未修改候选或真实业务测试。
- 单格测试委托将 [ObservationSandbox](../../../scion/observation/sandbox.py) 用作测试后端，限定本格输入、运行依赖、源文件和空临时目录。公开两条路径和测试委托合计 12 个子进程，96 次外部访问均为 `ENOENT`。本机与默认固定路径 8 个子进程，64 次外部操作中 56 次成功，只有标记改为只读后的 8 次写打开得到 `EACCES`。即使不主动枚举路径，已知路径读取仍可成功。
- 公开主体均通过独立 checker 并重算目标。CVRP 的车队超限为 0，两条路线总距离 15。Warehouse 的分车数与成本为 (0, 800)。三条 CLI 路径在各时点均报告可行，关键目标与各自公开检查一致，CVRP 主算法实际启用。未对每份 CLI 解另做一遍独立检查，不据此推断一般算法等价或性能。
- I8d 另检查子进程正对照不成立、缺记录、不可解释错误、无可用隔离和额外输入。无可用隔离不能回退到宿主，固定派发计数保留，临时工作区清理。测试用例通过表示对照有效、故障被检出。实际权限看逐进程字段 `status`，出现 `conflict` 就不能宣称隔离通过。

## I8e 子进程环境修订

[修订前 20 条](records.jsonl)与[修订后 20 条](records-after-env.jsonl)中，8 个本机及默认固定子进程都从收到合成环境标记变成未收到。其余字段逐项相等。临时标记可读问题原样保留。两次都未打开任何真实确认文件或读取模型凭据值。

- [solver 环境](../../../scion/runtime/subprocess_runner.py)与 [Verification V3/V4 测试子进程](../../../scion/verification/tests.py)共用允许列表，仅读取 PATH、PYTHONPATH、按现有约定命名的 `SCION_*_DATA_ROOT`。固定 PYTHONHASHSEED，可修改范围（surface）只取当前明确的求解参数。Verification 仍前置实际候选目录并禁用外部 pytest 插件自动加载。宿主本身的 provider 配置和正式评价策略不变。自定义问题使用其它变量名或额外 pytest 插件时需另核兼容性。
- [七项专项用例](../../../scion/tests/test_candidate_environment.py)包括真实单元和回归 pytest 子进程以及正式和固定路径的模拟求解器。用构造环境核对模拟 API key、代理配置及其他未声明标记不传入，数据根与正确 surface 保留。修改模拟凭据不会改变 `_effective_scion_env`，修改真实运行参数会反映出来。上述两条路径没有额外缓存键需改，未新增环境快照或凭据日志。
- 这是对环境直接继承的修订。默认路径仍按兼容约定传递解释器和数据根路径，不构成主机账户、进程或文件隔离。I8c 仅演练受控小例，不能替代正式入口。应优先按 [I9](integration.md) 核对两题完整树、选定 surface、同格进程权限、测试入口和真实配对路径，再考虑新正式研究。

## 失败记录与范围

- 首次 CVRP 测前公开主体达到 `OUTPUT_LIMIT`，未进入独立 checker。后续按[修订](design.md)启用既有有界诊断，保留公开总限额。修订后第一次运行 6 项通过，为另存逐进程结果又运行一次 6 项通过，I8e 后原流程再运行一次 6 项通过。三次各 20 个正常子进程，均另含受控故障用例。未给失败记录补作成功。只保留后两次逐行输出。
- I8e 专项最初 7 项均失败。第一次改动漏掉进度上报所需的 surface，4 个 solver 测试失败，3 项通过。改为直接从构造完成的子环境取本次 surface 后 7 项均通过。
- 演练未做实际独立抽样、真实确认、外部模型调用、提名或披露。未验证真实运行账户、研究进程全时段、正式 solver 与 Verification 全路径的挂载。合成哨兵和测试委托不授予任何放行权限。原 268 条缺证、旧 4 项未运行、E4 和原始 B0 结论均不变。

## 回归结果

I8e 前的固定漏斗、I7 和既有 P7 检查共 192 项通过。修订后，按下列三条 pytest 命令分别有 6 项测量、362 项组合回归（含 7 项新用例和先前的 192 项）、3 项两题外层检查通过。后者使用 mock 响应及原生检查路径，不调用模型。6 项测量通过与正式环境的 8 个文件权限冲突同时保留。

## 复算

在仓库根目录运行。先用空白父环境，测试自身只注入合成标记。首条 pytest 输出以 `I8 ` 开头的 20 条 JSON，每份含题别、时点、路径、本格读取、标记出现与否、允许公开的目标和操作码。不要覆盖已有记录。在当前源码上得到修订后行为，修订前记录来自原始代码。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
A=scion/experiments/v0.5/p7_isolation_rehearsal
env -i PATH=/usr/bin:/bin PYTHONPATH=scion:. "$PY" -B -m pytest -q -s -o addopts= -p no:cacheprovider "$A"
env -i PATH=/usr/bin:/bin PYTHONPATH=scion:. "$PY" -B -m pytest -q -o addopts= -p no:cacheprovider \
  scion/scion/tests/test_candidate_environment.py scion/scion/tests/test_runner.py \
  scion/scion/tests/test_verification*.py scion/scion/tests/unit/test_cli_data_roots.py \
  scion/scion/tests/test_cvrp_solver_vrp_smoke.py scion/scion/tests/test_cvrp_protocol_smoke.py \
  scion/scion/tests/test_fixed_candidate_funnel.py scion/scion/tests/test_p7_public_isolation_probe.py \
  scion/scion/tests/test_p7_prospective_isolation.py scion/scion/tests/test_p7_confirmation_audit.py
env -i PATH=/usr/bin:/bin PYTHONPATH=scion:. "$PY" -B -m pytest -q -o addopts= -p no:cacheprovider \
  scion/scion/tests/test_warehouse_direct_outer_smoke.py scion/scion/tests/test_cvrp_direct_outer_smoke.py
```
