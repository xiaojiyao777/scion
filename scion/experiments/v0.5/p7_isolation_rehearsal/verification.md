# I9c 正式 Verification 中的 pytest 隔离

2026-12-26 北京时间，实施前设计。继承 [I8 记录](README.md)、[I9 接入要求](integration.md)、[V3](../../../design/scion-architecture-v3.md) §3、§4、§10、§13、§16 和 [direct-runtime 补充](../../../design/scion-architecture-v3-v0.4-direct-runtime-addendum.md)。本项仅涉及 V3 单元与 V4 回归测试的子进程、验证内求解调用的故障传递。确认面板的独立性和实际保管另核。

## 路径与权限

- 显式使用隔离正式 runner 时，VerificationGate 保持 V1、V2、V3、V4、V5–V8 顺序。V3 和 V4 各启一个新隔离进程，使用问题规定的正式测试文件和独立的临时目录。默认本机 runner 保留既有行为。隔离模式中必须获得两个声明的正式套件。文件缺失、路径越界、空套件均停止，不回退到其他文件、宿主 pytest 或已完成的开发检查。
- 使用问题声明的正式求解依赖。当前候选的可执行目录、文件和配置进入只读工作区，测试文件及其专属依赖取自问题根，覆盖冲突即停止。单元测试看不到回归输入。保留完整算法目录中的新增 Python 模块。拒绝链接、目录替代套件、未登记的工作区文件和外部数据挂载。子进程可见范围不含仓库、另一份候选、日志、原始数据根和父环境。解释器、pytest 自身依赖和问题运行时均只读。清空环境，禁用第三方插件自动加载，沿用现有进程、文件、网络隔离。
- H/C 开发自测使用开发用例和公开依赖。正式 V4 采用问题配置中的 tests/test_solver.py。CVRP 用 data/tiny_development.json。Warehouse 原测试依赖 data/instance_small_1.json、data/instance_small_2.json、data/instance_small_3.json、data/instance_medium_1.json、data/instance_medium_2.json。正式套件进程有权读取本套件的全部测试依赖，和每个正式 solver 进程只挂当前单格输入分开。以上支持文件必须计入当前曝光，按内容和真实来源与独立面板查重。演练仅在临时测试树给这五个位置写入公开开发例副本，不读取实际面板或正式业务数据。
- 单套件沿用 60 秒进程墙钟。额外限制 CPU 60 秒、地址空间 2 GiB、三流合计 4 MiB、临时空间 64 MiB、文件描述符 64 个。上报数值计数、实测墙钟、CPU、最大常驻内存和输出字节。未经授权的环境、原始 stdout/stderr、pytest 自由诊断和子进程路径不能成为宿主读文件的指令，不能进入后续 H/C。

## 失败路由和验收

1. 用原套件及临时公开输入核对两题实际收集和执行的测试数量。另以程序自检验证只读候选实际生效、允许的输入可读、父环境及本套件之外的标记不可读。缺文件、符号链接、空目录不能变成跳过。保留现有单项合法跳过的数量，整套跳过不能算通过。
2. 子进程确实执行的失败断言仍为原轻度拒绝。缺失依赖、收集不全、无可用隔离、启动或清理失败、无可靠退出状态不能变成候选研究失败，沿 FormalIsolationError 路由。保留中断。V5–V8、独立 canary 与 perf guard 收到此异常时须继续向上传递。普通 solver 失败仍沿原路径。
3. 禁用隔离选择时复跑现有 check_unit_tests、check_regression_tests 和验证回归。隔离模式下核对两套件及 gate 实际使用的 runner，检查失败时后续阶段未执行。原 Contract、veto、ready、Protocol 判据及历史投影保持不变。只跑公开离线演练，不调用模型、确认入口或旧批。

## 公开离线验收记录

[VerificationGate](../../../scion/verification/gate.py) 和[两个正式检查](../../../scion/verification/tests.py)在 runner 明确启用 `isolate_formal` 时采用[隔离执行](../../../scion/verification/isolated_pytest.py)。预检先核对声明的套件和支持文件，另起一个只含自检样例的进程检查 pytest 可用性。自检不挂载已核对的正式套件、其数据或候选，不计入下表。正式检查每次重新取用当前文件，不复用预检结果。子进程接入 runner 已有的进程取消机制。

原始套件经实际 VerificationGate V1–V8，两题的 canary 与 V4 都使用临时公开开发例。下表是[测试](../../../scion/tests/test_isolated_verification.py)核对的实跑数量。Warehouse 的 14 项测试只用一个开发例填充五个路径，不能推断生产输入覆盖率。

|问题|V3 运行 / 收集|V4 运行 / 收集|跳过|仅破坏临时候选 solve，原套件不变|
|---|---:|---:|---:|---|
|CVRP|26 / 26|2 / 2|0|V4 轻度拒绝|
|Warehouse|19 / 19|14 / 14|0|V4 轻度拒绝|

- 首次两题在 pytest 日志初始化时遇到只读的 `/dev/null`，框架按套件未完成停止。现将日志写入隔离进程自己的 `/scratch/pytest.log`，保持原只读挂载。临时目录不向下一套件延续。
- 另用模拟标记核对真实候选新增模块、非候选同名模块、候选伪造的同名套件、单元与回归相互不可见、环境变量、读写和别名、网络、其他格与日志。正式执行的空套件、全跳过、缺包收集失败、提前零退出、缺支持文件、目录或链接替代均未放行。允许原测试单项跳过并保留计数。单元或回归断言失败均停止后续步骤。
- [子进程](../../../scion/verification/formal_pytest_child.py)只经结果通道传数字计数。宿主检查进程状态并拒绝计数缺失、异常或与完成情况不符的成功结果。真实取消回调、清理报错、异常输出和超时等分支另以故障注入核对。中断继续抛出。六个求解调用入口对隔离异常逐一验证透传。检查结果中不含打印、断言和异常原文。
- 结论限于 I9c 正式套件和上述验证调用。进程内计数与退出码用于执行完整性检查，不对同进程内恶意篡改 pytest 作独立证明。H/C、历史与正式反馈的完整披露链仍须在组合入口对照。正式数据保管和独立面板排重另验，本记录不批准独立确认。

从仓库根使用 claw 环境的 Python 和 `PYTHONPATH=scion:.`，运行 `python -B -m pytest -q -o addopts= -p no:cacheprovider --tb=short scion/scion/tests/test_isolated_verification.py scion/scion/tests/test_verification*.py scion/scion/tests/test_candidate_environment.py`。2026-12-26 北京时间，134 项通过，其中新增 26 项。新增 Python 文件通过 Ruff 检查。

## I9c 复核修订设计

复核发现两处错误归因。原 gate 在正式 runner 接手前可能把缺失的 canary 记成候选重度失败，首次求解后丢失文件又可能让 V5–V8 跳过并通过。仅对显式正式隔离启用以下规则。

1. 预检和运行时从问题目录及 runner 声明的数据根解析 canary，保留原路径逐级检查，拒绝链接、缺文件、非普通文件和越界。不从当前进程工作目录或任意环境变量捡取同名替代品。对正式回归及源码依赖检查预期文件和目录形态。
2. 共享求解、复用结果和宿主加载实例时分别检查本次输入。案例不可加载、消失或被链接替代，统一用 FormalIsolationError 阻断，不生成候选判负、跳过通过或 stale 淘汰结论。候选求解错误或解反序列化失败仍按原判据拒绝。
3. 离线验收覆盖未配置、配置失效、已派发后失效、单独检查与共享检查、宿主读入故障、声明的数据根和伪造依赖。非隔离运行沿用原配置判据及跳过语义。

复核修订后的同组回归共 **156 项通过**，其中本文件关联的新测试共 48 项。新增的 22 项中，4 项覆盖配置空白、缺文件、链接和不可解析的 JSON，2 项对比候选失败时输入仍在与已丢失的处置，12 项分别对 V5–V8 注入文件丢失、适配器读取异常和候选输出错误，1 项核对声明的数据根及共享执行后不可切换来源，3 项覆盖工作区依赖类型不符。这里只核验路径、类型和可加载性，同一路径下内容被另一份可解析普通文件替换仍依赖保管侧控制。

正式 solver 和 pytest 共用工作区装配函数后，另以 `-k 'dependency_cannot or original_suites or canary_configuration'` 重验两题完整 gate、依赖类型和 canary 配置，9 项通过，均属前述用例。
