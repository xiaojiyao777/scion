# P6 明确本次订单和自主修正解释

[预注册 A](../../../docs/experiments/v0.5/v05-p6-focus-a-preregistration-20261213.md) · [预注册 B](../../../docs/experiments/v0.5/v05-p6-focus-b-preregistration-20261213.md) · [离线依据](../../../docs/experiments/v0.5/v05-p6-focus-offline-20261213.md)

两次独立分配，按 A、B 顺序串行。两者均为 investigation，正式阶段为零。预检、冻结、运行均为一次性操作。保留样本、顺序、冻结文件及停批处置，终态不续跑。禁止将评审或预检材料作为研究输入。

- [live.py](live.py) 创建全新源码、正式数据、公开实例、题面及自然库副本。研究模型在隔离工作区中只能读获配内容。两批独立使用 [A 原件][a]与 [B 原件][b]。
- [exercise.py](exercise.py) 使用原生 CLI 在首个 H 请求处拦截生成，仅检查呈现并结束。实际求解的离线验证另见上次记录。[exposure_check.py](exposure_check.py) 检查可识别输入，保留 268 条未证的历史曝光路径。
- [series.py](series.py) 沿用串行载体和共享停批策略。每批分别演练、冻结并只读审计。[dispatch.sh](dispatch.sh) 在两个冻结件都通过时依次调用。若 A 停批，B 保留未运行行。探针不属于研究。外部目录包含实际命令、分配、历史材料和敏感研究记录，不提交到仓库。
- [packet.py](packet.py) 构造匿名证据。先给两名独立评审各自的 quality 目录，双方初评封存后才开放相应 process 目录。证据按不可信数据只读处理。[audit.py](audit.py) 查原文、时间点和处置，[reconcile.py](reconcile.py) 对齐事件。最终是否同一判断、实测和行动须再比对语义。

## 只读审计

下列命令在仓库根执行，不生成模型请求。保持默认断言。原件路径依赖本机留存。

```bash
set -eu
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_focus_live
"$PY" -m pytest -q -p no:cacheprovider "$D"
for study in a b
do
  root=/home/clawd/research/scion-experiments/v05-p6-focus-${study}-sol62-20261213
  FOCUS_STUDY="$study" PYTHONPATH="$root/source/scion:$root/source:$PWD/scion:$PWD" "$PY" "$D/series.py" audit
done
```

[a]: /home/clawd/research/scion-experiments/v05-p6-focus-a-sol62-20261213
[b]: /home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213
