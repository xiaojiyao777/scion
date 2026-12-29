# 订单变化中的主动发现与反证响应

[预先设计](design.md) · [配送](cvrp/design.md) · [仓配](warehouse/design.md) · [独立判读](../p6_scope_review/review.md)

六槽使用相同运行配置，题方和审计程序位于研究目录之外。每位研究者收到的初始树只有一份当前主单，无旧库。指定条件只在题面给出相对于主单的变更和待核对的业务预期。没有隐藏执行、预置候选或延迟 ready。原生研究投影保留 H 的标准题面及 H/C 实际请求中的当前问题。两题的新输入、参照源码、执行证据和独立复核见各题目录。

## 本机复核

仓库根目录执行。脚本用项目已有解释器和经过隔离验收的 P6 调度器，运行时源码取固定 Git 版本。检验范围、资源和终态规则见[预算](design.md#硬上限与停批)。目录均在 /home/clawd/research/scion-experiments 下。

```bash
E=scion/experiments/v0.5
N=$E/p6_scope_live
PY=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$N:$E/p6_choice_factorial:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:."
export P6_SCOPE_STAGE=/home/clawd/research/scion-experiments/v05-p6-scope-stage-20261229
export P6_SCOPE_WAREHOUSE="$P6_SCOPE_STAGE/warehouse01"
export P6_SCOPE_REHEARSAL="$P6_SCOPE_STAGE/carrier02"
export P6_SCOPE_EXAMPLES=/home/clawd/research/scion-experiments/v05-p6-boundary-offline-20261229/matrix01
"$PY" -B -m pytest -q -p no:cacheprovider "$N" "$E/p6_scope_review"
"$PY" -B "$N/scope_close.py" --status
"$PY" -B "$N/scope_close.py" --audit
```

状态读取需已有分配。终态复核只在批次完结后使用。保留的题侧校准、演练和历史样本为复核依赖。单测通过也不能补缺失原件。研究目录、准备资料和独立评审分别为 v05-p6-scope-sol62-20261229、v05-p6-scope-stage-20261229、v05-p6-scope-review-20261229。

## 仅此批的执行次序

1. [scope_plan.py](scope_plan.py) 绑定 7ad499a8 的研究端、正式分割和逐槽问题。[scope_batch.py](scope_batch.py) 使用已有串行执行、物理计量、硬停、回收和原件复核。凭据只在已创建完整分配、通过静态检查并将要核路由时加载。配置缺失或不能解析时零调用，全六行留作未运行。
2. 离线 carrier01 在第一槽把 H 正常的动态题面误判为错误分发，后五槽未运行。修正读取逻辑，核现有 H 标准字段和每次真实用户区。原件和拒绝原因保留。carrier02 是新目录完整演练。测试脚本真实执行主单和后续单，每侧真实独立检查，前两槽走隔离首筛，其余槽演练放弃后由下一 H 结案。开放题在演练中也有预设变更，不计自主性。替身模型没有可用代理。
3. [scope_preflight.py](scope_preflight.py) 逐行重算题侧、演练和留存，核已知历史、正式排除、程序版本、输入和准入。首次准备才执行 `bash "$N/driver.sh" --prepare`。在研究目录写入运行输入，在准备区 frozen 留存源文件及逐项记录。准备不会启动真实研究。
4. [once.sh](once.sh) 只能在冻结成功后启动一次。执行前复核版本和留存，单次路由与探针后顺序运行。任何失败不覆盖旧文件。若需外部停止，写入研究目录下 operator/execution/stop-batch。不得在终态重启。
5. 真正写完全表终态后，[scope_close.py](scope_close.py) 对账成本、有效行、逐槽源码、实收和未运行行，才在独立目录生成两位评审各自的初卷。若结算对不上或发布失败，只查原件，不得重新派发。初卷生成不代表双评完成。两人各自锁定第一读后再开放第二读，保留全部原票及分歧，按[评审说明](../p6_scope_review/review.md)核实。
