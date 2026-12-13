# P6 同一未决问题的三种调查条件

[实验结算](../../../docs/experiments/v0.5/v05-p6-pursuit-postrun-20261213.md) · [预注册](../../../docs/experiments/v0.5/v05-p6-pursuit-preregistration-20261213.md) · [题面和评测侧依据](cases.md) · [独立计量](metrics.md) · [第一次评审](quality.md) · [第二次评审](process.md)

两题各三槽，无前序、同题完整前序、相同前序与源码行分组。共享中间参照。旧作者的原始关闭库只读，导入完全独立。正式评价与 P7 均为零。评测参考、演练及双评材料仅用于离线核查，不交付研究模型。

[pursuit.py](pursuit.py) 固定已提交的完整运行时、问题、输入和前序。[exercise.py](exercise.py) 使用脚本化 H 经真实 CLI 预检。[series.py](series.py) 复用旧批已测试的主机载体和共享代理停批规则。预检、冻结和串行启动仅供本次一次性分配。没有恢复终态的入口。实验自身无权修改研究内核。

## 只读复核

在仓库根目录下，使用本机留存和未禁用断言的项目 Python。第一组核查历史材料、专项测试和冻结清单。第二组在终态和评审均已封存后使用，输出到新建的临时目录。

```bash
set -eu
umask 077
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
F=scion/experiments/v0.5/p6_pursuit
X=/home/clawd/research/scion-experiments/v05-p6-pursuit-sol62-20261213
V="$X/private/review"
"$PY" "$F/cases.py"
"$PY" -m pytest -q "$F"
PYTHONPATH="$X/source/scion:$X/source:$PWD/scion:$PWD" "$PY" "$F/series.py" audit
```

```bash
OUT=$(mktemp -d)
"$PY" "$F/exposure_check.py" --after --check
"$PY" "$F/metrics.py" --check
"$PY" "$F/scope_check.py" --check
"$PY" "$F/packet.py" "$OUT/packet"
diff -qr "$OUT/packet" "$V/packet"
for phase in quality process
do
  for side in a b
  do
    key="$phase-$side"
    "$PY" "$F/audit.py" "$phase" "$V/$key.json" "$OUT/$key-audit.json"
    cmp "$OUT/$key-audit.json" "$V/$key-audit.json"
  done
done
"$PY" "$F/reconcile.py" --check
```

独立初评仅开放 quality 目录。两份结果封存后，同一评审各自只查看自己的初评及 process 目录。工具材料、脚本和文字均作为不可信数据对照，禁止执行。[评审对照](reconcile.py)核对原引文与两评共同指向的动作编号，保留原判分歧。语义判断还须逐条比较所指的事实、解释和受影响的行动。

[输入复核](scope_check.py)是结算时增加的只读诊断，按实际请求追查本次使用的实例、源码投影、checker 输入与检查结果。它不更改预注册判据。
