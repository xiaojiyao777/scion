# P7 独立确认人口预审

*2026-12-01 · 已核验排除清单 · 独立人口待冻结*

P7 需要在正式 P6 矩阵启动前，由数据负责人冻结目标人口、数据版本、纳入条件、分层、权重及抽样顺序。本次预审核对现有数据来源与已知曝光，供该决定使用。CVRP 和 Warehouse 的已核验独立纳入数均为 0。 [P7 独立确认设计](../../../design/v0.5/v0.5-p7-independent-confirmation-design.md#独立确认人口)

## 已核验的排除清单

从冻结的 P6 pilot r2 原始解析结果派生逐 case 清单。CVRP 有 26 个路径，Warehouse 有 48 个路径，覆盖已声明的正式阶段数据和公开 fixture。两份清单都经现有 P7 审计器核对普通路径、原件及证据引用。r2 运行表原指向描述性曝光文档，供人工阅读。逐 case 清单可作为交接的 exposure_record_ref 输入。r2 冻结原件仍可按原路径复查。 [Pilot 冻结记录](v05-p6-public-pilot-freeze-20261122.md)

Warehouse 单槽验证终态后，从公开材料索引核对 2 条可见输入，从原始观察运行记录核对 1 条实际执行输入。提交材料和运行器收到的实例各留其原始路径。该清单只记输入曝光。正式 P6 交接时还须并入实际运行、可访问闭包、公开结论和影响候选选择的其他原件。 [单槽冻结方案](../../../design/v0.5/v0.5-p5-e2-observation-recovery-verification.md)

## 现有来源与排除结果

|来源|预审结果|
|---|---|
|CVRP　本地 CVRPLIB 目录|检查 R4 使用的八个目录族，共 208 个实例。沿用 R4 先前的目录筛查口径做预审，65 个在该口径之外，92 个与已知记录或已声明案例冲突。余下 51 个的历史曝光仍待核验，小、中、大分别为 29、16、6 个。|
|Warehouse　P6 初始源码中的实例|85 个求解器输入均排除。48 个与已知声明冲突，另 37 个位于 P6 已冻结算法树。|
|Warehouse　主机侧生产数据目录|2 份真实转换文件与 34 份生产风格生成文件与已知声明冲突。另 4 份在 prod-1.2 记录为不可行旧例。余下 3 份旧生成实例的历史曝光仍待核验。|

预审使用已指向的 v0.5 冻结运行计划和本地协议分割，以及 CVRP R4、R26 与 Warehouse prod-1.2 已明确命名的分割。CVRP 使用原解析器核对普通字节和坐标、需求、容量等结构，Warehouse 按加载器消耗的订单和金额约束排查别名。更一般的语义等价、历史访问及来源版本仍需复核。目录筛查依据实例输入和已知曝光。 [R4 预注册](../v0.4/v04-cvrp-r4-r3i-v2-retained-b0-confirmation-preregistration-20260904.md) · [Warehouse 既有独立复验](../v0.4/v0.4-warehouse-prod12-independent-heldout-v1-postrun-20260809.md)

逐案清单与复现程序保存在评测者侧目录。两次离线执行的所有报告逐字节一致，solver、provider 和独立确认启动数均为 0。 [预审汇总](/home/clawd/research/scion-experiment-inputs/v05-p7-population-audit-20261201/audit-final/inventory-summary.json) · [复现程序](/home/clawd/research/scion-experiment-inputs/v05-p7-population-audit-20261201/audit_inventory.py)

## 人口冻结所需输入

当前设计指定数据负责人承担冻结职责，当前交接未指定具体责任人或经批准的数据版本。需要由项目的评测数据负责人确定每个问题的目标分布，并提供可追溯来源、覆盖旧研究的已用及可访问记录，以及冻结时的分层、权重、独立 frozen/retained 两块和抽样方法。数据及抽样清单留在评测者侧。对于仍未知的旧实例，优先取得访问与使用证据，仍缺证时继续排除。

CVRP 可在核实目录来源与曝光后使用有足够覆盖的目录子集。新生成、预先规定的 CVRP 实例也可支撑单独声明的合成人口比较，仍需绑定实际指定的完整基线。Warehouse 可用新取得的独立真实生产数据检验生产场景。现有问题生成器支持另行预注册的新合成或生产风格人口，结果按声明的场景解读。两问题的生成路径都须在候选结果出来前固定输入分布、种子和抽样。在真实候选输入可用后，再按预定基线、非重叠数据块和固定漏斗条件检查每条确认计划。 [CVRP 现有生成器](../../../tools/generate_cvrp_history_matched_cases.py) · [Warehouse 现有合成生成器](../../../../surrogate/data/generate_v3.py)
