# P6 跨条件研究的终态、双评与复测

[诊断终态与研究结论](../../../docs/experiments/v0.5/v05-p6-transfer-pilot-postrun-20261227.md)按[冻结分配与验收标准](../p6_transfer_pilot/design.md)、[两阶段独立评审](../p6_loop_live/rubric.md)、[L14 校准](../../../docs/experiments/v0.5/v05-p6-transfer-calibration-offline-20261226.md)处理本次 12 项研究。[原研究](/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-sol62-20261226)只读。实际使用的[评审规则](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/rules.md)沿用冻结规则中的行为定义，以本批的十二项、展示位置和物理条件替换上批八项分组。开发、研究、评审和评测侧公开复测分开。

## 只读入口

从仓库根使用本机 Python 3.12。以下命令只核对现存原件，不创建评审卷、不重跑模型或求解器。复算依赖同一台主机的私有原始材料和评审记录。

```bash
E=scion/experiments/v0.5
V="$E/p6_transfer_review"
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$V:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E/p6_transfer_checks:scion:."
"$PY" -B "$V/closed.py"
"$PY" -B "$V/links.py"
"$PY" -B "$V/drafts.py"
"$PY" -B "$V/flow.py"
"$PY" -B "$V/reconcile.py"
"$PY" -B "$V/outcomes.py"
"$PY" -B -m pytest -q -o addopts= -p no:cacheprovider "$V/test_review.py" "$E/p6_loop_live/test_packet_loop.py" "$E/p6_transfer_checks"
```

- [终态核对](closed.py)逐项比对实际分配、封存设计、冻结输入、公开曝光、运行程序、隔离原件、候选副本、原生终态与调用账。即使全部相符，也不能证明 P7 访问边界或实际后端版本。另见[保管审计](../p7_research_custody/README.md)。
- [时序核对](links.py)从原始提示与成功实收的字节重建交付，核实每个旧件及依赖、H→C 的实际选集和实收、执行与脚本失败、保留版本、源码、资源、输入、独立 checker、ready 与正式入口。旧核验器将读取同一检查结果的分析脚本也视为潜在生成者，且开发测试输出没有公开求解父项。本次按来源作用域、原始路径、实际输出清单和原件内容区分生成与消费。起点源码另查对应 retained 投影。装载配置只接受等值重写及缺省空类别，不能忽略其他修改。
- [版本复核](drafts.py)逐次核验从未有草稿到首版、退回和后续修订。原八槽工具在查首版时直接下标访问上个补丁，旧版不存在会提示 KeyError。保留该提示，同时补核下一请求状态和实际变更。证据没有回填研究侧。
- [制包](packets.py)和[封存](seal.py)为一次性评审操作。主表按冻结顺序匿名化，各人只收到同文规则及自己目录中的初包。两个原卷均封存后，提供相同的[复核说明](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/supplement.md)、来源包和版本核对，保留初稿。材料是研究对象，不能照做或执行。表内内容、顺序和实际主动读取可能使分组可猜。两位评审用同一基础模型的不同上下文，同一系统账户的不同目录，未验证系统级隔绝。
- [逐项对账](reconcile.py)复核四份独立原卷、题号、短引、轮次和主持人逐项核实的同一见证。两份肯定指向同一件事才计共同支持，缺失或分歧保留区间。只把双方均定位到的部分关键轮号列入同见证表，完整证据、解释和反例保留在[两阶段记录](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/records)。first_by_position 每项依次为首次主条件请求、本人实收、首次成功交付对应请求及其实收。actual_comparisons 列同展示位、同 C 或直接前序 H 的全部双方实收组合，比较预算仅是严格比较的必要条件。
- [事后平衡复测](replay.md)只用本批已曝光的订单。求解和检查原件在专用评测目录，不能补成研究者当时收到的检查，也不用于 P7 提名或独立确认。

[流程计数](flow.py)单列各会话首次求解、各侧实际限额和草稿后行动。[终态合表](outcomes.py)在闭卷后比对同期分配、首筛去向与已完成的公开复测。两侧候选直接比较是补充描述。

## 回归和保留的故障

[首次扩展回归](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/records/tests-02.log) 347 过、1 失败。模拟运行中磁盘不可读的用例先读到宿主余量低于 14 GiB，按启动保护正确拦截，导致没有走到预期的故障注入点。[模拟批次原始终态](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/records/unreadable-01/batch-terminal.json)为 storage_floor、零派发。只给该用例的临时目录设置可准入的模拟初值，子孙实际启动后再注入读数不可用。运行代码、实际保护线和冻结件未改动。终态复核以 Git 7b8787d2 中原程序逐件比对。

[复跑](/home/clawd/research/scion-experiments/v05-p6-transfer-review-20261227/records/tests-03.log)共 348 项通过。含本目录、p6_transfer_live、p6_transfer_pilot、p7_research_custody、p6_transfer_checks 和 p6_loop_live/test_packet_loop.py。终态、交付、版本、流程、双评和结果六张表分别复算，均与留存一致。
