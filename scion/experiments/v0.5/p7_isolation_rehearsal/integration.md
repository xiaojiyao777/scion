# I9 两题正式求解路径的单格隔离接入建议

2026-12-26 北京时间 · [I8 原件和结论](README.md) · [P7 前瞻设计](../../../design/v0.5/v0.5-p7-prospective-isolation.md) · [V3](../../../design/scion-architecture-v3.md) · [direct-runtime 补充](../../../design/scion-architecture-v3-v0.4-direct-runtime-addendum.md)

后续实现和离线结果见[正式求解设计](formal.md)、[正式套件](verification.md)及[I9 实测](../../../docs/experiments/v0.5/v05-p7-formal-isolation-offline-20261226.md)。下文保留测前判断。

本页先按演练时的实现列出现状，再设计正式接入。[I8e 环境修订](README.md#i8e-子进程环境修订)已收紧变量传递。下述逐格挂载、独立保管和完整接入仍待实现。V3 §3、§8–10、§16 将运行隔离、数据暴露、正确性和配对比较分开。V3 要求清理环境和独立进程，P7 另要求每次求解只能接触当前格。I8 测的是后者。任何隔离增强都要保留完整算法、不改变 Contract、Verification、Protocol、Safe Features、Decision 和调度，不由 host 选择机制或裁剪履历。

## 一、I8e 修订前的调用链

以下是代码核对。没有读取真实环境变量值、代理设置或凭据日志。I8 的进程实测另列。

|路径|当前机制|接入点|
|---|---|---|
|公开观察|[ObservationSandbox](../../../scion/observation/sandbox.py) 启动时传空环境并清空子环境，设置临时目录和 Python 固定散列种子。[bootstrap](../../../scion/observation/bootstrap.py) 仅为本次输出管道设置 `SCION_OBSERVATION_RESULT_FD`，[wire](../../../scion/observation/wire.py) 向它交付内容。主体、checker、分析不共用可写挂载|沿用既有公开权限。正式 CLI 不得接到公开数据或材料目录|
|开发测试|[development.py](../../../scion/verification/development.py) 的 suite/probe 使用空环境和显式设置的 Python、pytest 变量。各自有工作树与问题运行时挂载|单独复核可见闭包。不能用此路径的拒绝记录代替正式 Verification|
|正式验证|[VerificationGate](../../../scion/verification/gate.py) 的 V3/V4 按配置运行单元和回归测试。[tests.py](../../../scion/verification/tests.py) 的 `_run_pytest` 复制宿主环境并前置工作树，独立于 solver runner。后续候选 canary 和运行检查还会用注入的 solver runner|单独隔离 V3/V4 的 pytest 进程，保留真实测试套件、依赖、测试目录和原判据。不能通过少跑测试、空目录或跳过套件使其通过|
|P6 正式求解|[CLI](../../../scion/cli/commands/init_run.py) 创建 [LocalSubprocessRunner](../../../scion/runtime/subprocess_runner.py)，[canary](../../../scion/protocol/experiment/canary.py) 和[配对阶段](../../../scion/protocol/experiment/stages.py) 将两侧各自的工作区、数据和参数传给它。子进程环境继承 PATH、PYTHONPATH 和所有 `SCION_` 前缀项，固定 PYTHONHASHSEED，按参数覆盖或移除 `SCION_SELECTED_SURFACE`，向 PYTHONPATH 前置工作树|在组合入口给 Verification 运行检查和两侧 Protocol 使用同一隔离后端。检查重验证、stale reconcile 及复用路径|
|P7 固定漏斗|[FreshCopyRunner](../../../run_fixed_candidate_funnel.py) 对每次求解做独立复制、计数和清理。默认委托仍是上述本机 runner。工作区外的 case 路径保持为宿主路径。主流程与 retained 都用同一个 runner|保留逐次复制、计数及清理。将同一隔离后端注入 delegate，覆盖两侧与 retained。执行前只用受控小例核对环境，不对真实面板额外试跑|

[模型客户端](../../../scion/proposal/llm/client.py)使用的 `SCION_API_KEY`、`SCION_BASE_URL`、模型设置与[数据根](../../../scion/cli/commands/data_roots.py)的 `SCION_PROBLEM_DATA_ROOT` 均符合修订前 solver 的前缀规则。当设置在同一父环境且未清除时，规则允许它们进入子环境。固定确认没有 provider 调用，也应独立清理环境。仅凭代码无法断言某次运行设置、读取、记录或外传过这些值。I8 仅用专用的无敏感模拟变量。

## 二、建议接口和数据流

1. 保留 [Runner.run_solver](../../../scion/runtime/runner.py) 参数、RunResult、超时、取消和统计接口。一个进程对应一个候选或比较器、一个 case、一个 seed。问题包给出**正式**可执行文件、适配层和依赖声明，不借用公开入口的裁剪规则。主进程按协议解析真实来源，校验文件类型及路径边界，只读暂存该次实例和完整执行依赖。不要把数据根、完整工作区的其他样本、仓库、用户目录或其他比较的可写路径挂载给求解进程。完整候选原树和对照原树另存，防止执行闭包丢失新增模块或改变实际配置。
2. 进程只见相同的中性本格路径。每次单独使用空临时目录，隔离网络和进程，禁止复用上一格的文件、缓存、输出和调用状态。隔离启动失败不得转入本机非隔离执行。当前格内部使用的路径可映射，原始名称和解析关系只在评测侧保存。P6 正式用过的输入在清理前按两侧各自保存，含临时工作区来源、失败和重复使用。
3. 环境从空白构造。仅设置内部解释器、固定资源设置、当前临时空间、必要的进程内通讯项和本次明确选择的 surface。未选 surface 时不继承旧值。问题确需的自定义参数须逐项声明并验证类型，不能直接继承 `SCION_*`。宿主路径和前缀搜索不跨进程传递。不能只改一处过滤函数，还要核对 [验证测试入口](../../../scion/verification/tests.py) 与 [solver 环境构造](../../../scion/runtime/subprocess_runner.py)。I8e 已共用过滤函数，现阶段仍允许问题数据根和解释器搜索路径。
4. CVRP 保留完整 policies、正式 adapter、距离模型、solver_runtime、实际数据格式依赖和固定入口。通用路径与 `SCION_CVRP_DATA_ROOT` 只供宿主解析，子进程直接取得本格文件。验收核对当前算法实际激活、回退和正式遥测语义。Warehouse 逐字节核对本侧实际注册表、算子和求解配置，保留问题已有默认或注册表选择，验证依赖与配置不被别侧替代。两题不在通用层解释算法、目标或判断可行性。
5. 结果和 stdout/stderr 均按非可信数据处理。由宿主管理限额和本次输出通道，宿主只读取自己创建的本次结果。复核 [标准输出转存](../../../scion/runtime/runner.py) 和固定入口对转存内容的解析，子进程文本不携带宿主读取权限。完整解、可行性、目标重算与运行诊断分别按原合同处理。给出真实 CPU、墙钟、输出、内存和启动费用；保留原软预算与总保护时间，不给失败补跑。确认材料和原始指标不进入研究上下文。
6. 不可用隔离、无法装配闭包、共享存储和无法归因的启动故障归基础设施或未评价。保留已派发、已完成、未运行和缺证，禁止把它们用于算法学习或当成某个候选失败。实际已执行的候选错误、超时、比较器异常和双方异常保留原有分侧归因。沿 V3 保留同一已验证树进入后续阶段及既有失败路由，不能让评测侧故障改变已完成的 Decision。

## 三、接入验收顺序

|用例|通过条件|
|---|---|
|I9a 环境及可达性|在真实 CLI 及固定驱动中以合成小例替换外部数据。两题每侧先验证本格可读。给另一格、另一侧输出、运行日志、工作树外数据和父环境分别放不同的测试标记，所有未授权目录、直接读、别名读、写打开和环境继承都必须被拒。并测未派发位置的可达范围。只给父环境合成标记，不放真实凭据|
|I9b 源码及运行一致性|选定和未选 surface 都测，核对两题原版与含新增允许模块的完整树。CVRP 检查激活和格式加载。Warehouse 检查显式注册表的确生效，避免意外使用默认算子。两侧核对真实调用参数、每格原始输入、解、独立重算、预算和超时。限时随机波动与装配错误分别报告|
|I9c Verification 与披露|两题均经正式测试子进程及候选运行检查。无成功正对照、漏套件、原生失败变成功或诊断泄露都不通过。核对 H/C 投影、开发测试、历史导入、材料依赖、正式反馈及无候选结案。确保既有 veto 和 ready 语义完全不变|
|I9d 矩阵和故障|公开合成网格走真实配对 canary、筛选、扩样、验证、frozen 和单独 retained 入口，保留未自然打开的阶段及失败。不伪造放行。分别注入无隔离、缺文件、输出异常、超时、中断和清理失败，核对归因、处置、资源上限和零回退。各格审查临时空间、读取来源与私有输出，测试文本输出不得授权读取其它文件|
|I9e 全程保管|对真实运行账户、权限、时序、研究侧可见投影和访问记录另做验收。按原计划在全部选择、提名和比较器锁定之后取外部随机输入，两块在首次求解前同时封存。披露延迟到所有位置处置结束。保留历史冲突和旧缺证，跨问题统一审计|

I9a–d 是正式研究接入前的工程验收建议，I9e 还依赖新的前瞻研究计划、实测与保管记录。I8 使用的测试委托固定了单个公开例、参数、最小依赖和收集方式，不能直接替换正式后端。这里不开放任何新的独立确认，也不给旧批重做提名。
