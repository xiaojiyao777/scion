# 晴浦配送的公开订单资格检查

## 测前设计

2026-12-14。[B 第 03 槽的自然笔记][note]建议保留早期搜索，在同一时限内尝试联合重分和重排两条路线。原三车满载单上的离线改进可能因为压缩搜索时间而消失。[先前评测程序](../p6_delivery/cv.md)测过三车版本，含路线日志的树不符合 C 的导入限制。这里检验在全新四车条件下，按真实 C 草稿权限实现这一方向是否有可以辨别的收益或反例。不给新研究者本设计、实现、筛选记录或结论，不运行旧研究脚本。仅检查执行机会，不涉及模型请求、正式提案、Protocol 或 P7。

- 订单名为「晴浦配送」。四车各限 20，18 个客户，需求为两组 2、3、4、5、6 和两组 3、4、6、7 的混洗，总需求 80，至少存在一个完整装箱方案。仓库位于 (43, 37)。用 Python 的 `random.Random` 从 2026121401 到 2026121404 顺序生成至多四份候选。每份独立打乱需求，依客户顺序取 x ∈ [0,143]、y ∈ [0,108] 的整数坐标，重合重取。整数欧氏距离。完全从生成规则制备，生成不依赖任何题库或既有输入。生成用的序号与求解种子独立。
- 主种子固定 **29**，唯一参数 `time_limit_sec=0.25`。这是传给完整求解器的参数，算法本地时限 200 毫秒，保留 50 毫秒退出。保留内部 solve、隔离进程、独立 checker 和整次会话动作耗时。基线 R 和临时草稿 T 每份按 RT、TR、RT 顺序连续三对，逐行串行，最多 24 次完整求解与 24 次独立检查，无热身、补跑或调参。三对用于检查计时波动，只算一个订单、一个种子。
- 基线采用当前完整 policies，逐文件对照 B 的运行件。T 采用[先前评测实现](../p6_delivery/cv_delivery.py)，删除新增的 `json` 导入和交接路线日志，允许依原顺序最多查看六对，适应四辆车。尾段让时仍为 30 毫秒，合并人数上限仍为 12。主测前保存本设计、代码、四份输入、计划和两棵算法树。每份候选只把一份当前订单交给独立的原生公开 C 会话，使用占位 H 做目标绑定，实际执行 base/draft、草稿预检及独立 checker。B 的公开配置按每份至多 6 次求解和 6 次检查收窄，公开计量墙钟 60 秒、CPU 36 秒、存储 256 MiB。请求每次墙钟 8 秒、CPU 4 秒、内存 256 MiB、输出 1 MiB。隔离、输入、权限、求解、独立检查、资源或留存故障即停余批，保留失败和未运行行。
- 每行复核实际请求、完整树、交付解与 checker 输入，另算覆盖、容量和距离。入选须六行一致通过、四条非空路线、零车队超限，内部 solve 小于 250 毫秒，无进程或观察超时。T 三次均须至少完整考察一对，尾段耗时不超过 30 毫秒且未触及原退出预留。按 R 终值减 T 终值计算净缩短，交接到 T 终值另记。三对中至少两对同时有局部和净缩短且无净损失，算可重复改善。至少两对净损失且无净缩短，算反例。优先选首个满足两者之一的订单，选中即停。若四份均无此信号，才选首份同时满足上述资格底线、三对全平且 T 每次完整核查六对均无局部收益的订单，标明只检验无收益边界。其他情况不选。保留选择前的全部拒绝、各次终值和未运行原因。不得将选择后的表现外推为总体收益、实时保证或独立改进证明。

[note]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213/runs/slot-03/public_research/materials/000010.note

## 资格结算

**第一份订单 2026121401 命中可重复改善条件，按计划停止。** 实测 1 单、1 个种子、3 对，共 6 次完整求解和 6 次独立检查。失败和拒绝均为零，其余三份候选均记未运行。测前使用第一份候选在独立目录做过一次零求解预检。六行均通过 checker，复算均为四条非空路线、每车载重 20、覆盖完整、零车队超限。

|次序|ALNS 轮数 R / T|R 终值|T 交接|T 终值|净缩短|T 尾段毫秒|
|---|---:|---:|---:|---:|---:|---:|
|RT|25 / 21|785|785|756|29|3.83|
|TR|30 / 24|774|785|756|18|3.74|
|RT|20 / 22|785|785|756|29|4.23|

[执行原件][public]的三次 T 都按合并客户数、再按路线索引排序，在**第 4 对**首次缩短。旧三车单只有三对可查。尾段起点由探针记录距离，未另记交接路线。六行均在第 6、14 轮刷新到 905、785。[第二对的 R][r2]第 29 轮继续降到 774。这里 T 的局部缩短是 29，相对配对 R 的净缩短只有 18。没有单独减时对照，不能把两者的差额全归因于尾段让时，也未证明 756 为最优。

内部 solve 字段 R 为 150 毫秒、T 为 124 毫秒。R 到达原搜索退出预留，T 均在触及预留前返回。求解进程 0.479–0.556 秒，checker 进程 0.050–0.058 秒，会话动作 0.689–0.850 秒。公开服务计量墙钟 9.018 秒，CPU 8.994 秒，含会话准备和留存。六行的进程和会话动作均超过 0.25 秒，题面须明确内部求解参数。不同计时口径和主机波动均保留。

[设计][design]、[分配][plan]、[两棵树][trees]、[逐行结算][results]和[日志][log]均在评测侧。后续准备只取[入选输入][input]及[名称和实参][spec]。本次由评测者用测试 H 绑定验证草稿路径，未经历研究者自主编写、正式审批、正确性门控或晋升。新单已经过筛选，不能充当独立确认的样本。

### 只读复核

以下命令在仓库根执行。检查原件和 10 项合成测试，不启动求解、检查进程或模型。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_handoff
"$PY" "$D/cv_case.py" check
"$PY" -m pytest -o addopts= -q -p no:cacheprovider "$D/test_cv_case.py"
```

[design]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/design.md
[plan]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/plan.json
[trees]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/trees
[results]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/results.json
[log]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/run.log
[input]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/input.json
[spec]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/spec.json
[public]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/2026121401/public
[r2]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/cv/2026121401/public/observation-000004/subject.result
