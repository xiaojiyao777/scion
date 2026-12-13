# P6 给定前序时的配对诊断

这是[四对八槽预注册](../../../docs/experiments/v0.5/v05-p6-transfer-preregistration-20261213.md)的一次性研究和离线复核程序。真实分配只用冻结导出的 Scion。这里的参考解、曝光清单、样例生成、评审与成本核对均在评测侧。诊断不写入正式 P6 或 P7。

## 复核封存的实验

在仓库根目录使用原环境，需原始私有卷、两个前序研究的指定输入及原提交。脚本按这个研究的绝对位置找数据。保留 Python 断言。以下命令不会向 provider 发请求、调用求解器或覆盖原件。

```bash
umask 077
root=/home/clawd/research/scion-experiments/v05-p6-transfer-sol62-20261213
python=/home/clawd/miniconda3/envs/claw/bin/python
dir=scion/experiments/v0.5/p6_transfer
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH="$root/source/scion:$root/source" "$python" "$dir/launch.py" --audit
export PYTHONPATH=scion:.
"$python" -m pytest -q "$dir/test_review.py"
"$python" "$dir/exposure.py" --check
"$python" "$dir/exposure_after.py" --self-test
"$python" "$dir/exposure_after.py" --check
scratch=$(mktemp -d)
"$python" "$dir/review.py" "$scratch/packet"
"$python" "$dir/postrun.py" "$scratch/packet" "$scratch/measurements.json"
review="$root/private/review"
diff -qr -x RULES.md "$review/packet" "$scratch/packet"
cmp "$root/private/measurements.json" "$scratch/measurements.json"
for phase in quality process
do
  for reader in a b
  do
    name="$phase-$reader"
    "$python" "$dir/check_reviews.py" "$phase" "$review/$name.json" "$scratch/$name-audit.json"
    cmp "$review/$name-audit.json" "$scratch/$name-audit.json"
  done
done
```

- `study.py` 从指定提交导出运行时，重定位已知输入，按随机种子固定顺序。`cvrp.py`、`warehouse.py` 提供问题侧数据与独立计算。`offline.py` 为每题执行脚本化前序和一对当前演练，使用实际公开服务、checker 与延续目录。`rehearse.py` 用模拟终态分别检验正常计量和故障停批。准备、演练、冻结与启动只用于原始分配，不要在终态上重复执行。
- `exposure.py` 依据已记录的历史清单、旧批指定压缩卷、正式实例和预留人口复算八份输入。它会流式解压冷存卷检查指定记录。`exposure_after.py` 核对本批公开输入、脚本、实际 subject/checker 及新增可辨实例。无法据此排除动态生成或历史缺证。
- `review.py` 复核原始请求上下文、回读字节和测量输入。质量包和过程包用保存在私有卷的同一组随机编号。[质量规则](quality.md)只给两名新评审第一阶段使用。两份初评封存后才分别给[过程规则](process.md)及过程包。预览只用于检查已关闭槽的文件结构。禁止把预览、分配表、原目录或另一人的评语给评审。
- `postrun.py` 按原生终态、逐槽派发、公开记录、保留树和输入 token 复算。索引占比是实际 user_prompt 内紧凑 JSON 的字节比例，不代表模型 token 份额。可用公开资源检查点与缺失的精确总计分开保留。
- `check_reviews.py` 仅核对盲号、时间顺序和引文。引文定位在原 trace 的 response 字节区间内。引用落在同一回复不代表语义一致，须另外比较旧事实、条件、解释和实际行动。
