# Scion agent entry

Scion studies how an agent can improve a complete combinatorial solver over time.
Keep the research question, the runnable branch and independent evidence distinct.

## Start with the live task

Read these short handoff files in order before changing code, docs or experiments.

1. [Onboarding](scion/docs/AGENT_ONBOARDING.md) explains the stable model and boundaries.
2. [Current state](scion/docs/status/current-state.md) records what has actually been verified.
3. [Task](scion/TASK.md) identifies the open question and the next check.
4. [Reading profiles](scion/docs/READING_PROFILES.md) points to relevant designs, tests and evidence.

Use the user's current scope and any applicable prior authorization. A dated plan,
old command or historical permission is no reason to launch a fresh study.
Keep the development assistant, experimental provider and independent reviewers
separate. Never substitute a model from the chat for a frozen experimental model.

Check the live checkout and process state before acting.

```bash
git status --short --branch
git log -5 --oneline --decorate
tmux list-panes -a -F '#{session_name}\tdead=#{pane_dead}\tstatus=#{pane_dead_status}\tpid=#{pane_pid}' 2>/dev/null || true
```

Reconcile discrepancies with the user. Check scientific status against terminal
records, metrics and the registered analysis. A dead pane only describes a process.
For experiments, read the [runbook](scion/docs/operations/experiment-runbook.zh.md)
and the specific study linked by current state. Check retention before counting
files. Follow explicit references within that study. Avoid bulk scans of old runs.

## Protect the research boundaries

Before core or control changes read [V3](scion/design/scion-architecture-v3.md)
in full, then the [direct-runtime addendum](scion/design/scion-architecture-v3-v0.4-direct-runtime-addendum.md).
V3 governs, including the public research and investigation extensions.
Check the relevant module design, actual call path and failure tests.

- Keep core problem-neutral. Algorithms, objectives, feasibility and telemetry meanings
  belong to the problem. Avoid extending legacy operator-shaped configuration.
- Give the agent the complete safe algorithm workspace and preserve verified branch
  heads. Keep hypothesis choice and experiments autonomous. Avoid host-selected
  mechanisms, compulsory use of tools, hidden ranking and new quality gates.
- Preserve Contract, Verification, veto, ready, Protocol, held-out isolation and
  deterministic Decision. Keep offline assessments outside the research runtime.
- Do not introduce Trust/Hash authority, object identity, leases, signing,
  registration, receipts, duplicate closure, distribution, deployment, packaging,
  build or service work.

Update the live snapshot when evidence changes. Keep dated results and failures
in their study reports. Use the root README for product context only.
