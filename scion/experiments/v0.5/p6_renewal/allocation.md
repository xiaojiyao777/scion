# P6 E3 独立重新分配

本批沿用 [P6 原机制设计](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md) 和 [前一次预注册](../../../docs/experiments/v0.5/v05-p6-formal-replication-preregistration-20261208.md) 的研究问题、12 份题面与参考、四个层、原双评和两个主比较。2026-12-14（北京）生成 [新批目录](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214)。四槽新订单诊断、此前两次中断的分配及其结果均独立留存，不拼接，不补跑，不参与新样本量选择。此处记录测前可复算事实，启动以正式部署文件和实际执行记录为准。

## 分配与精度

- 唯一研究号 `v05-p6-formal-renewal-plan-20261214`。框架 `b8b027db144795fc4f12fd31052612365486a525`，两套完整起点与 12 月 8 日冻结树逐文件同字节。研究调用 `gpt-6.2-sol`、high、本地 127.0.0.1 的 8080 端口。Python 3.12.12、SciPy 1.17.1。代理后端修订未知。
- 由系统随机源一次独立抽取任务、臂序、分析、盲号四个 64 位种子，分别为 `12953168933526375822`、`10996847218304009002`、`17942131167450058513`、`14090306907912087804`。CVRP 与 Warehouse 各有诊断、开放两层。每层在三题中有放回抽取 25 组，共 100 组，每组同题同初始源码同正式配置，组内独立随机排列 A/B/C。固定顺序串行跑 300 槽，禁止选优、换题、重启、递补或把余额移到别槽。
- A 无公开观察，B 有公开观察，C 加同一 campaign 跨 attempt 的材料可见性。三个臂的目标均为 `formal_target` 四个正式阶段。B/C 沿用原预算及配置，`code_evidence_guidance`、`early_code_abandon`、`group_source_rows`、`link_research_notes` 全关。每条命令只增一个 `--stop-on-proxy-unavailable`，另按本批根和顺序重绑路径。
- 以原同模型 pilot 的无符号不一致和未知上界输入、原分析程序复算。每层 24 组的 B−A、C−B 规划半宽分别 0.19348、0.20292，每层 25 组为 0.18902、0.19825。25 是同时达到 0.20 目标的最小值。规划精度不保证实际区间。

|每槽限制|诊断|开放|
|---|---:|---:|
|物理调用|48|192|
|外层墙钟秒|1,800|7,200|
|每次求解的回退秒数|1|5|
|B/C 公开墙钟秒、CPU 秒|300、180|1,800、1,200|
|B/C 公开记录上限|512 MiB|2 GiB|

整批上限为 36,000 次物理调用、1,350,000 秒单调墙钟（375 小时）、1,200 正式阶段，B/C 公开墙钟 210,000 秒、CPU 138,000 秒，subject、analysis、checker 分别 12,000 次，公开记录上限相加为 250 GiB。P6 外部确认次数为零。SDK 与 Scion 的重试均为零。另有一次独立工具探针额度，不记研究样本，目录或空路由检查不生成。首组启动前拒绝探针时整批登记未运行。

## 运行和验收边界

批次单调时钟从第一槽准入流程起算，不重置。组间配额等待与冷存计入整批时间，单槽成本由实际槽时长单独核算，保留外层原始时间。首组 CVRP 诊断最低可用空间 22 GiB，原动态保护底线 18 GiB、20 万 inode，另按组和槽预留。存量、压缩、准入和停止细节见 [容量](capacity.md)、[冷存](cold.md) 与 [节奏](pacing.md)。单槽正常失败和无候选原样保留。遇共享代理不可用、鉴权、余额、模型漂移、隔离、持久化或正式数据绑定故障即按规则停批，当前槽保留原状态，其余登记具体原因和 `not_run`。终态缺失、互相矛盾亦阻止后续准入。中断矩阵只能据实报告，不能充当完整 E3 验收。

两位评审独立接收同一脱标签原件和参考，先封存各自完整初评，再核对同一最早可复核结论的字节、实际语义、证据范围和具体下一步。可支持有据放弃及无收益发现。记录工具暴露等盲法限制。分歧、缺证及未运行保留在全分配分母和未知敏感性中。主指标是可核验研究结论，按原程序汇总四层等权配对差、同时区间、随机化与任务聚类敏感性。支持实际增益要求点估计至少 0.20、区间下限大于零、半宽不超过 0.20、未知敏感性下限非负。区间上限和敏感性上限均低于 0.20 时不支持目标增益，其余证据不足。机制细节、工具使用、材料读取和实际行为变化另外报告，不参与运行选择。

P7 只预留 Warehouse 第 2 组 C/A/B、CVRP 第 4 组 B/C/A，即每问题首个开放三联组。最多六次、1,620 个求解子进程、34,560 秒墙钟，零生成。仅接受该槽正式晋升的终态完整 champion 以及该槽实际保留的完整起点。不得以模板替代实际起点或从其他组补选。全部槽位交接、P6 双评和实际曝光核清之前不启动确认。

## 离线证据和复核入口

1. [实际分配](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/assignment.json) 和 [原生命令](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/run-plan.json) 已通过原生任务校验和回放。300 个新 ID 与两批旧号无交集。盲号、参考和面板均在运行输入之外。
2. [首 H 检查](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/check-render.json) 经真实 CLI 和 mock 在 36 个任务与臂组合的第一次 H 截止，核 12 份共有上下文、held-out 和私有引用隔离。[正式网格](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/grid-and-alias-audit.json) 与原顺序、seed、时限一致，两题共 36 个动作与阶段网格，72 个绝对路径只读实例及工作区别名排除通过。早期离线检查隔离 HOME 时丢失用户级 typer，恢复正常 Python 用户包位置并保留环境白名单。网格初次直接比较混入旧单例历史记录，改为仅对比同名网格、别名与阶段键，未重跑求解。
3. [计划曝光](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/private/check-p7-planned-exposure.json) 检查 1,054 个源码文件、101 个输入及配置、6,298 条已知路径和 247 个归一化键。两个独立面板各 12 个 frozen 和 12 个 retained，已知路径、字节及归一化无冲突，本批计划缺口为零。12 月 6 日 268 个历史未知曝光仍保留。12 月 8 日封存时自身缺口为零，本次重读有 749 个证据引用在原路径不可用，实例路径及字节仍纳入核查。实际曝光、其他研究及历史缺证后续仍要独立核对，本次不出具独立性结论。
4. [离线载体检查](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/operator/carrier-offline-preflight.json) 仅核算首组准入时点，生成、真实求解及正式阶段均为零。原始候选保留 `launch_authorized=false`。另行冻结时由 `freeze.json`、`operator/deployment.json` 绑定实际准入策略和程序，明确获准后仍须在启动时重新检查。

仓库根目录下使用原解释器。原生渲染、网格审计、盲评和串行载体依赖同一主机上 12 月 5、7、8 日的只读脚本和原输入。首次建立全新空目录时才运行 `prepare.py prepare`。现有测前目录可执行下列复核，均无真实生成和求解。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
python_bin=/home/clawd/miniconda3/envs/claw/bin/python
study_dir=scion/experiments/v0.5/p6_renewal
"$python_bin" "$study_dir/prepare.py" preflight
"$python_bin" "$study_dir/carrier.py" check
"$python_bin" -m pytest -q -p no:cacheprovider "$study_dir/test_carrier.py"
```
