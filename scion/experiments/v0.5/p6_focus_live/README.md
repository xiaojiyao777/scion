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

## 终态和独立判读复核

[accounting.py](accounting.py) 在评测侧核对实际请求与首轮预检、模型、每次送达、原始输入和实参、求解器与 checker、用量覆盖和完整源码留存。真实轨迹只存工具名及输入 schema，工具描述由事前快照检查。失败的请求不证明反馈送达。对未完成的观察保留原因，核对合法解时查独立 checker。每一 H 的本人笔记按原始反馈字节计算首次完整直接送达和其后观察反馈。仅凭时序无法判定语义因果。

两批结算后，下列命令在前述环境下只对照原件。中间文件写入新的临时目录。第一轮、第二轮判读与核对文件分别独立留存。

```bash
umask 077
for study in a b
do
  export FOCUS_STUDY="$study"
  root=/home/clawd/research/scion-experiments/v05-p6-focus-${study}-sol62-20261213
  V="$root/private/review"
  OUT=$(mktemp -d)
  "$PY" "$D/exposure_check.py" --after --check
  "$PY" "$D/accounting.py" --check
  "$PY" "$D/packet.py" "$OUT/packet"
  diff -qr "$V/packet" "$OUT/packet"
  for phase in quality process
  do
    for side in a b
    do
      key="$phase-$side"
      "$PY" "$D/audit.py" "$phase" "$V/$key.json" "$OUT/$key-audit.json"
      cmp "$OUT/$key-audit.json" "$V/$key-audit.json"
    done
  done
  "$PY" "$D/reconcile.py" --check
done
```

A 的一个槽位在生成错误后更换 H。两份最初过程记录保存在 `process-*-first.json`。两位评审分别按会话拆分，得到 `process-*-sessions.json`，与核对采用的同一侧 `process-*.json` 正文一致。工具分别核对每段旧引文、正文到达、条件和行动，以新会话独立收到的证据作为判断依据。相同行动集只按一个槽计。

B 的[工具拒绝复核](feedback.py)是事后分析。只解析已投影的材料，捕获冻结版本的序列化字节并调用原解码检查，不运行历史脚本。使用上述环境执行以下命令。

```bash
root=/home/clawd/research/scion-experiments/v05-p6-focus-b-sol62-20261213
FOCUS_STUDY=b PYTHONPATH="$root/source/scion:$root/source:$PWD/scion:$PWD" "$PY" "$D/feedback.py" --check
```

## 结算与测试

[A 的订单指向与分会话证据](../../../docs/experiments/v0.5/v05-p6-focus-a-postrun-20261214.md) · [B 的自主研究与拒绝诊断](../../../docs/experiments/v0.5/v05-p6-focus-b-postrun-20261214.md)

两批冻结件、曝光清单、核算、匿名包、两阶段引文与汇总均已从原件复核。静态扫描历史文本时解析器有 `invalid decimal literal` 警告，未执行研究脚本。未识别的声明输入为零。静态扫描不证明动态数据独立。下列回归包含本项目录 29 项，共 119 项通过，含慢速故障回归。

```bash
"$PY" -m pytest -q -p no:cacheprovider -o addopts= "$D" scion/scion/tests/test_p6_shared_proxy.py \
  scion/experiments/v0.5/p6_focus scion/experiments/v0.5/p6_pursuit
```
