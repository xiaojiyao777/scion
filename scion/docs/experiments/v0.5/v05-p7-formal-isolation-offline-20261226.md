# P7 正式执行逐格隔离的离线验收

2026-12-26 北京时间 · [I8 旧路径冲突](../../../experiments/v0.5/p7_isolation_rehearsal/README.md) · [I9 接入约束](../../../experiments/v0.5/p7_isolation_rehearsal/integration.md) · [求解和资源](../../../experiments/v0.5/p7_isolation_rehearsal/formal.md) · [正式测试](../../../experiments/v0.5/p7_isolation_rehearsal/verification.md) · [前瞻设计](../../../design/v0.5/v0.5-p7-prospective-isolation.md)

**I9a–d 的两题公开用例通过。I9e 仍待核验。** 本轮使用模拟提案、公开开发小例及其副本、合成 VRP 和临时标记。重复用同一开发例是为了核对交付、权限和路径。没有独立抽样、真实模型调用、新的 P6 研究或独立确认。旧批 4、10、11、12 未运行，5、6 无候选。旧缺证、E3 与 E4 均保持原判。

## 实际接入

- [研究 CLI](../../../scion/cli/commands/init_run.py) 与[固定候选入口](../../../run_fixed_candidate_funnel.py)各增加 `--isolate-formal`。默认仍走原有本机后端，保留 I8 的权限冲突。选择隔离后，正式 Verification 与 Protocol 共用同一求解后端。固定入口保留私有起点、候选快照、原预算计数与条件放行，逐次复制由隔离后端承接，避免复制整棵含数据的树后丢掉来源。主流程与 retained 一致。准备检查 `--check` 不派发，无法证明后端可启动。
- 由 [CVRP](../../../scion/problems/cvrp/adapter.py) 和 [Warehouse](../../../scion/problems/warehouse_delivery/adapter.py)分别声明依赖。[共享装配](../../../scion/runtime/formal.py)核对工作区、必需文件、完整算法目录和输入根，正式求解与正式 pytest 共用。[求解进程](../../../scion/runtime/isolated_solver.py)从空环境启动，挂载本侧只读源码、受控运行时和本次唯一的 `/input/case.json` 或 `case.vrp`，只在独立临时空间写入。受控解释器和库仍由宿主提供。读取本侧注册表和 surface。返回值通过有限管道读取，文本不能授权宿主打开文件。公开观察和开发自测保留各自的权限。
- 正式 V3 和 V4 分进程，只挂各自套件与声明的依赖。[预检及拒绝](../../../scion/verification/isolated_pytest.py)保留计数和受限摘要。CVRP 分别收集 26、2 项，Warehouse 分别 19、14 项。Warehouse 的 5 个固定输入名均用同一个公开开发例填充。实际 V4 会看到整套授权样本，所有样本都要计入研究曝光并与未来独立面板核对。求解子进程不取得这批测试依赖。
- 每次求解在输出目录 `formal_execution/execution-*/` 保存请求、可取得的本格原始字节、执行清单和状态计量。按实际调用留存，重复使用仍逐次保存。未取得输入或未启动的失败不补造原件，已派发但中断前未取得启动通知时保留未知。正式套件、完整源码、原始指标、成功与失败处置仍需和主流程输出一起保管。目录不得进入研究索引或导入包。

## 实测

下表限于[求解与版本测试](../../../experiments/v0.5/p7_isolation_rehearsal/test_formal.py)及[入口测试](../../../experiments/v0.5/p7_isolation_rehearsal/test_formal_routes.py)中的指定正常路径。每项从[本轮留存目录](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/evidence)逐次核对请求、本格原件、清单和终态。秒数按进程累计，墙钟含装配及清理，CPU 为沙箱计量。并行开发机的数字仅用于检查计量。

|路径|两题合计求解次数|墙钟秒|CPU 秒|核验结果|
|---|---:|---:|---:|---|
|直接及固定委托，选择和缺省配置|8|5.59|5.23|新增合法模块可读，本侧实际注册表生效，配送主算法启用。逐解复算可行性与目标|
|研究 CLI，模拟正式 H/C|12|8.54|8.13|各题 Verification 求解 2 次、配对 canary 2 次、正式首筛 2 次。各完成 1 个正式轮次|
|原生固定候选入口|20|14.39|13.32|每题 2 次 canary 加 8 次扩筛。无行为变化的候选均因胜率停止，决定为 continue_explore，终态 NOT_CONFIRMED|
|单独调用阶段|16|11.79|10.99|每题分别运行首筛、validation、frozen、retained 各一对，全部得到有效配对。没有把这四次直接调用当成上行放行|
|公开观察、交接与后继 H|12|8.55|8.16|两题各完成一轮正式筛选，后续 H 读取历史及笔记后按脚本主动注入模拟客户端错误终止，退出 20|

前四行共 56 个进程。每个进程均读到本次正确字节，未继承合成环境项。对其他输入、其他结果、运行日志、未派发位置分别尝试列目录、直接读、别名读和申请写打开，共 896 次均返回 ENOENT。标记为测试专用。最后一行用原程序，在评测端加入仅限宿主的标记，检查每轮 H/C 结构化上下文和用户提示，未见该标记、执行记录或输出根路径。以上检测不能外推到所有字符串和全部真实部署。

材料联验使用[原脚本](../../../scion/tests/test_p6_research_arms.py)的 C 组及链接笔记选项。H 读当前检查并选择笔记，C 收到交接、记录新笔记、读取基线及草稿检查。首稿的否证测试失败，ready 被拒。修改源码后重新测试、通过、送评。后续 H 得到允许的筛选历史、两份笔记与公开依赖。模拟错误只用于止步，无真实代理请求。无候选和 fresh import 权限另见研究回归。没有人为要求真实研究必须执行该脚本。

## 故障、修订与保留

- [首次直接测试](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/direct-first.log)17 过 2 败。固定复制误把空注册表映射成宿主目录。改由隔离后端从不可变快照逐次装配，两种注册表状态复测通过。
- [入口首轮](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/entrances-1.log)3 过 4 败。临时配送树遗漏开发清单，测试又假设首筛一定选择首个文件。补齐原声明并核对 Protocol 实际选出的单对，4 项复测通过。[材料首轮](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/materials-1.log)装载树遗漏专属开发测试文件，补齐原文件后通过。保留测试装配错误和 [pytest 日志路径修订](../../../experiments/v0.5/p7_isolation_rehearsal/verification.md)。
- 复核又发现预检异常被包装、外层停止原因丢失、canary 缺件可能被判重拒或跳过、路径先规范化再核查、留存复验失败可能覆盖前序决定。已补相应路由。预检、V3、Verification 求解、配对 canary、首筛中分别模拟后端不可用，CLI 均以 blocked_infra 停止，零完成轮次，预检零调度。模拟外墙钟在 pytest 或求解运行中触发，均保留 OUTER_HARDWALL_EXCEEDED 和退出码 124。固定入口无法启动时保留一次已计费派发，零回退。
- 以模拟上游 Decision 单独验证 retained 存储错误和中断时保留已完成的决定，未生成留存成绩。原生固定入口只达到扩筛。另测目录代替文件、链接与越界、清理错误、伪装转存引用、无效输出、超时、取消、已接受分支复核和不兼容的自定义 gate。基础设施失败不作为算法学习结果，求解进程自身的失败仍走原归因。

## 验证范围和未完成项

[合组记录](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/isolation-final.log)共 118 项通过，包括 I8/I9、48 项正式验证专项和 P6 跨条件检查。另有[运行与活动流程回归](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/regression1.log)508 项、[观察、材料与研究权限](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/projection.log)360 项、[协议、分支和中断](/home/clawd/research/scion-experiments/v05-i9-offline-20261226/regression4.log)301 项通过。各组存在重叠，前两组较大回归在并行修订期间执行，最终合组复验了共享工作区装配与入口。没有对整个仓库作全量通过声明。

在仓库根目录、具备本机沙箱依赖的 claw 环境下复核公开用例，使用新的 pytest 临时目录，避免覆盖既有记录。

```bash
PY=/home/clawd/miniconda3/envs/claw/bin/python
env -i PATH=/usr/bin:/bin PYTHONPATH=scion:. "$PY" -B -m pytest -q -o addopts= \
  -p no:cacheprovider --tb=short scion/experiments/v0.5/p7_isolation_rehearsal \
  scion/scion/tests/test_isolated_verification.py scion/experiments/v0.5/p6_transfer_checks
```

仍需 I9e 核查真实研究与评测账户权限、输入来源、旧材料与测试曝光、真实时序、保管与访问记录、完整成本和未运行位置。路径与类型检查不能防止有权的宿主在同一路径换入另一份可解析内容。需在全批实现和提名锁定后才取得外部随机输入，同时封存两个独立区块。未完成这些条件前，不能使用该结果宣称独立算法收益。
