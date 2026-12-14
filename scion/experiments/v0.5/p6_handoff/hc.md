# 脚本式 H 到 C 的公开验收

## 测前范围

2026-12-14，开发线 `f86dd4d2`。按 [P3 会话合同](../../../design/v0.5/v0.5-p3-session-permissions-and-handoff.md)和[上次离线结果](../../../docs/experiments/v0.5/v05-p6-delivery-offline-20261214.md)核对现有入口。四个脚本槽，两题各一组有库与空白。每槽两次完整公开求解和独立检查。另留至多四次公开求解给回归和故障排查。公开输入及条件取各题独立选定的 `input.json` 与 `spec.json`，只把新订单替换到 [B](../../../docs/experiments/v0.5/v05-p6-focus-b-postrun-20261214.md) 对应原树的公开开发样例。分别从 B 松岚 03 和 Elara 02 的公开目录导入，其他历史不导入。不给后续模型提供本脚本、验收树、对照结果或筛选记录。

- 以 CLI 的 investigation 模式、O/M 开启、笔记引用和分组显示开启运行。保留 B 公共配置和正式数据排除，限制每槽两次主体和检查。离线脚本覆盖创意回合，禁止真实派发和正式评测。给一段正式额度使 H 提交动作可用，实际正式阶段必须为零。
- H 读源码和当前输入。有库时另读前序笔记。试图直接交接前序或公共输入应被拒，之后只选择本 H 的一份笔记。H Contract 通过后 C 才可读取副本。依赖、未选笔记和通用历史不能进入 C。拒绝与返回的字节均从下一轮实际投影核对。
- C 先申请过量资源，再以合法分配观察 base。第一稿含未授权的 `import json`，观察必须在启动前拒绝，开发测试须给 C8 预检结果。读回后完整重交去掉导入的修正版。松岚侧只换随机移除与最差移除的排列，仓储侧给重装的随机顺序再按托数从大到小稳定排序。两种改动只测试能否表达、修正并测量，未采用评测者的双路线或二分实现。
- 同槽 base 和第二稿实际新单、种子、参数、预算、执行源码、runner、checker 逐项核对。C 回读包含完整解的输出前段和独立检查全文。正观察后未通过最新开发测试的 ready 仍须被拒。用完 20 个 C 动作后在最终选择中主动 abandon。下一次 H 读取已发布的 C 笔记，有据 conclude_research。错绑、反例 veto 和成功 ready 另以已有回归覆盖。
- 只记工程可达性与拒绝。脚本无自主研究、独立科学判断、收益确认或外推意义。失败保留原件，禁止恢复终态。

## 实际经过和结果

[四槽逐项结果][passed]均通过原件回放。B 导入共 267 和 90 项，按对应库的索引、来源、引用边和内容逐项核对。每个有库 H 都读取了一份前序笔记。四个 H 分别交接一份新笔记，C 均看到并读回独立副本。副本未携带其引用的其他材料。两次直接交接前序、两次交接公开样例都被拒绝。C 对四份未选笔记、两份前序和两份原地址的读取请求均被拒绝。脚本为了测试拒绝而有意猜测地址。

|新单 / 历史|脚本回合|base 终值|修正稿终值|两次求解进程耗时（秒）|
|---|---:|---|---|---|
|晴浦配送 / 有库|31|785|834|0.519 / 0.500|
|晴浦配送 / 空白|30|774|834|0.489 / 0.499|
|滨澜 / 有库|31|(2, 8400)|(2, 8400)|0.218 / 0.349|
|滨澜 / 空白|30|(2, 8400)|(2, 8400)|0.250 / 0.212|

均为 seed 29。晴浦配送的求解参数为 0.25 秒，四次均使用四条路线，零车队超限。限时搜索受计时影响，同一起点两次返回了不同距离。交换破坏操作顺序的脚本稿两次变差。滨澜为 2 秒、最多 150 轮，重装次序调整两次持平。表中进程耗时含隔离启动，检查与留存另计。共 8 次完整求解和 8 次独立检查，检查均通过。晴浦逐次读回输出前 8,192 字节，含完整解，未读完遥测。滨澜四次均读回全文。八次 checker 全文送达，交付解逐项核对 checker 实际入参。

四次 16 秒请求均超出公开单次 15 秒上限，工具给出限制后改用 8 秒、4 CPU 秒、256 MiB 内存、1 MiB 输出。各槽两次实际求解的进程限额、检查限额和输入条件相同。四份第一稿都在观察启动前被拒，随后开发测试返回 C8。实物核对对应晴浦第 4 行、滨澜第 9 行。四份真实执行的第二稿都只移除了这条导入。两组均未把新稿送开发测试。四次正观察后的 ready 均得到 latest_draft_not_passing。四个 C 最终选择 abandon，四个后续 H 都读回了 C 笔记，并写出附引用的新笔记后主动结束。

这是受控脚本，动作和修正均由开发者预先设定。H 的提交计 4，C 的成功提交计 0。正式阶段、真实模型调用均为 0。按会话的实际行为，C 在正常动作期可选择 ready，使用满回合后才会收到带 abandon 选项的最终选择。应为最终选择和可能的 fresh H 另计调用。

## 留存和复核

[脚本](hc_check.py)由实际 CLI 构建各角色、控制器和 H Contract，只用脚本回合代替创意派发。为防意外启动，真实 provider、开发套件执行、Verification 和 Protocol 均设调用断言。首稿的 test_patch 走真实预检，未进入开发套件。独立的 [97 项回归][regression]涵盖错误绑定、不可重绑、错误交接、反例否决及成功 ready。另有 [16 项脚本回归和一项正观察仍不解除反例否决的回归][veto]。后一项额外执行一次公开 CVRP 求解和检查，故本项共 9 次，含对照四槽的 8 次。独立回归的测试反馈使用夹具。不能据此推断本脚本第二稿能通过开发测试或正式链。

[原件目录][out]内每槽含实际命令、保存的每回合输入、动作、公开材料与终态。以下情况均保留。

1. [零求解预演][dry]主动拦截第一次观察的执行入口，得到 INTERNAL_ERROR / not_evaluated，未开启求解和检查。未在此目录继续。
2. [首次汇总失败][failure]发生在晴浦有库槽正常结案之后。脚本最初误查 research_history.jsonl，那里只留下新 H 结案。C 放弃与 H 通过 Contract 应查 [campaign_summary.json 的 steps][steps]，与 [status.json][status] 中两次尝试相互印证。改为核对这两处后仅回放原件，余三槽分别以新目录执行。测前脚本和修改后的脚本分别保留为 script-before.py 和 after-accounting.py。测后加查两进程实际限额、获批 H 和两版草稿差异，四槽再次[只读通过][validation]。没有追加求解。
3. [单独的关闭检查][closed]在两个问题的测试控制器中尝试从已关闭的 H 和 C 读取原本可见的笔记，四次均直接抛出 INTERNAL_ERROR，未送达正文、未启动求解。首次输出异常时误取异常本身的 reason_code，改从 record 读取后重新做了这项零求解检查。

在仓库根复核当前原件。check 不执行研究，不发布新文件。run 只用于另有授权且输出目录全新的脚本验收。report 只从已经完成的四个目录复算并首次写出结果。

~~~bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scion:.
PY=/home/clawd/miniconda3/envs/claw/bin/python
DIR=scion/experiments/v0.5/p6_handoff
"$PY" "$DIR/hc_check.py" check
"$PY" -m pytest -p no:cacheprovider -q "$DIR/test_hc_check.py"
~~~

[passed]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/passed.json
[out]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc
[regression]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/permissions.log
[veto]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/new-and-veto.log
[dry]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/dry-cv/campaign/status.json
[failure]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/run.log
[steps]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/cv-library/campaign/campaign_summary.json
[status]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/cv-library/campaign/status.json
[validation]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/validation.log
[closed]: /home/clawd/research/scion-experiments/v05-p6-handoff-offline-20261214/hc/closed-handles.log
