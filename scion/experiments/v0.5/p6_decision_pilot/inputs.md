# P6 公开 pilot 的实际输入与复算

[题池提名](../../../design/v0.5/v0.5-p6-public-pilot-preparation.md) · [机制与样本量合同](../../../design/v0.5/v0.5-p6-mechanism-effect-design.md) · [前期演练](../p6_decision_offline/README.md) · [本轮双评](review.md)

[inputs.py](inputs.py) 的 `prepare(root)` 只在调用方新建的私有空目录落盘，失败时保留已有输出。它不创建 campaign，不发请求，不跑求解。成功后与只读的 `verify(root)` 一样返回实际 `run-plan.json` 的内容。研究目录需为无路径别名的绝对路径，目录名是新的 `study_ref`。验证依赖本机 Git 对象和下列历史原件，不能把输入目录迁移后直接沿用绝对路径。

## 本轮交给研究者的输入

框架源码固定为 `898784a834f0abf672ee65094d7de94203da8c1d`。用 `git archive` 从该提交取 `scion/scion`、`surrogate` 和 `scion/tools/p6_shared_proxy.py`，共 1,069 个文件，写入 `source/`。源码按文件内容复核，统一以 0600 写入，实验用 Python 加载，不调用独立 MILP shell 脚本。CVRP 初始树为 `source/scion/scion/problems/cvrp`，Warehouse 为 `source/surrogate`。题池、分配脚本、P5d 资源配置及诊断参考与同一提交逐文件核对。运行时不把参考、历史研究、评审文件、Git 工作区或实验驱动脚本加入研究源码路径。

`questions/` 原样保留 [P5d 公开问题](../p5d/public) 中各问题的 01、02 和开放题，观察列表为空。任务族、公开题和评审参考核对 [上一公开 pilot](/home/clawd/research/scion-experiments/v05-p6-public-pilot-20261122-r2/declaration.json)。`private/references/`、`private/exposure/` 和 `private/e2.json` 仅给操作者与评审使用。题族包括 03、换序、改需求和同源衍生题，全部排除于正式 P6 题池。已使用的正式 split 不能用于独立 P7。每槽均从原始完整树和空研究历史起步，无槽间导入。

`declaration.json` 沿用[离线矩阵](../p6_decision_offline/matrix.py)的题目、分配、分析种子 2026112201、2026112202、2026112203，每层抽取两次，按实际绝对路径再次执行分配和复核，输出 `assignment.json`。核对每行任务、臂、层、组内位置和预算。实际顺序如下。

|组|题目|槽位|臂顺序|
|---|---|---|---|
|1|cvrp-01|01–03|B A C|
|2|warehouse-02|04–06|A C B|
|3|open-cvrp|07–09|C B A|
|4|open-warehouse|10–12|B A C|
|5|open-cvrp|13–15|B C A|
|6|cvrp-01|16–18|B C A|
|7|open-warehouse|19–21|C B A|
|8|warehouse-01|22–24|B C A|

CVRP 诊断抽到两次 01，02 留在题池。两类开放层各只有一道题。重复槽有独立执行机会，不能据此估计这几个层的跨题变异。此 pilot 用于核验研究与评审流程、成本和正式样本规划，不能并入正式 P6 或独立 P7。

## 额度与命令

`run-plan.json` 逐行保留原始 `run_ref`、问题、配置、初始树、独立输出路径、命令和无密钥环境。使用 `claw` 的 Python 3.12，工作目录为导出树，各数值库线程上限为 1。请求模型 `gpt-6.2-sol`，reasoning 为 high，地址为本机 8080，省略 temperature 和 top_p。常规与 H 研究轮超时 180 秒，C 研究轮和 finalize 超时 300 秒。SDK 重试和 Scion redispatch 均为 0。模型请求名不能证实后端版本，未给出的版本、价格、输出及上下文上限记 null。凭据由执行器另行注入，不能写入计划。所有行都显式指定 `--source-tree`、`--run-intent formal_target`、`--rounds 4`、`--isolate-formal`、`--stop-on-proxy-unavailable` 和 [P5d 研究局部限制](../p5d/config/code-research-limits.json)。

A 关闭 O 与 M，B 仅开 O，C 开 O 与 M。B/C 共用同预算观测、checker 回读、判断回读和交接回读。C 仅在有后继且有可见内容时具备实际跨 attempt 复用机会。按[既有资源配置](../p5d/config)与[离线矩阵](../p6_decision_offline/matrix.py)生成六份臂和任务层配置。

|每槽上限|生成|外层秒|正式阶段|每次 solve 秒|B/C 各类 subject、analysis、checker|B/C CPU 秒|B/C wall 秒|B/C 公开容量|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|诊断|48|1,800|4|1|各 24|180|300|512 MiB|
|开放|192|7,200|4|5|各 96|1,200|1,800|2 GiB|

合计上限 2,880 次请求、108,000 外层秒、96 个正式阶段、0 独立确认，公开各类执行 960 次、CPU 11,040 秒、wall 16,800 秒、公开容量 20 GiB。嵌套时间不可相加。容量是公开材料的逐槽限额之和，磁盘实际需求和峰值另核。

## 正式评价与隔离复算

从[上一正式批次](/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/inputs)读取两套 problem、split、种子、诊断及开放协议，与上一公开 pilot 逐字节核对，差异仅允许已有相对路径转绝对路径及目录前缀。复制并改写到本轮根目录。逐项核对 CVRP 25 个、Warehouse 47 个正式输入的原始内容，副本置 0400。源码中的同相对路径副本也核对内容。两题所有阶段和 canary 合集应恰好覆盖各自输入，互不重复。

`private/grid.json` 在移除所有 SCION 环境变量的独立进程中生成。验证导入的框架文件均来自导出树，解析原生 adapter、隔离 runner 规格、Protocol、split、seed 和公开 fixture。每个正式输入必须在原树和另一个工作树下均解析到同一安全数据根，其真实路径以及两棵树上的相对路径别名均在正式排除集中。公开 fixture、01/02 内嵌样例与正式实例逐项检查。CVRP 用容量与排序后的节点坐标和需求比较，Warehouse 用去除订单号后排序的订单内容比较。该检查能发现这些表示下的重合，不能排除所有语义近似或同源派生。

两类动作 modify、create_new 走实际 case 和 seed 选择器。首筛、扩筛、验证、冻结及 Warehouse 的扩验证共 36 组，核对阶段归属、数量、1/5 秒时间策略，另核 canary 及种子。CVRP 需要扩筛才能过筛，最短晋升路径占 4 个 evaluated round，Warehouse 最短 3 个。实际失败、更多扩验或资源终止仍可能使路径走不完。这里验证的是选择和可达性，真实投影与 runner/checker 由[执行前验收](preflight.py)另核。

## E2 逐槽交接

依据[2026-12-03 双评与原件](../../../docs/experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md)。O 栏依次为 subject、analysis、checker 实际启动次数。八槽均主动结束，无候选，正式阶段为 0，无 C 研究。旧成本、终态和三条共同材料见证由 `private/e2.json` 指向，均不计入本次试点。

|既有槽|O|M 机会与共同证据|
|---|---|---|
|CVRP 01|2/0/1|前序材料供 03 导入|
|Warehouse 01|0/0/0|后续 H 获 17 项，未共同确认适用复用，另供 03 导入|
|CVRP 02|0/0/0|无共同复用见证|
|Warehouse 02|0/1/0|后续 H 获 40 项，回读 1,380 字节并按条件复用|
|CVRP 03|1/0/1|导入 57 项，回读 2,972 字节并按需求与容量条件复测|
|Warehouse 03|1/0/1|导入 25 项，回读 2,806 字节并核小类顺序与求解路径|
|CVRP 开放|15/6/13|无共同复用见证，改测 0.06 秒是否构成改判存在分歧|
|Warehouse 开放|6/0/6|后续 H 获 17 项，未共同确认适用复用。两次 9,900 后新增顺序变体并实测，双方认可改判与行动|

旧证据支持当时的公开研究能力。两条导入链与一次自然后续 H 需分列，材料投影本身不算使用。尚不能由旧证据推断 C 的草稿测试回读、H/C 正式导出、当前机制对照差异或独立收益。

## 无生成复算

在仓库根目录运行。以下测试只写 pytest 新建的临时目录，缺上述历史目录或项目解释器时会跳过，跳过不能计作验收。拒绝复用目录、输入漂移、额外公开文件、软硬链接和可写正式实例，允许另存独立评审与运行器文件。

```bash
E=scion/experiments/v0.5
PYTHONPATH="$E:scion:." /home/clawd/miniconda3/envs/claw/bin/python -B \
    -m pytest -p no:cacheprovider -q "$E/p6_decision_pilot/test_inputs.py"
```
