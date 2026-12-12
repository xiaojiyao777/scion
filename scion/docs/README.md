# Scion Documentation Index

*Last updated: 2026-12-13*

The repository-level entry point is [`../../AGENTS.md`](../../AGENTS.md). This
file is a subordinate index organized by document purpose; it does not define
current work, experiment authority, or runtime state.

## Read First

For a new agent session, use the exact order in
[`../../AGENTS.md`](../../AGENTS.md):

1. [Agent onboarding](AGENT_ONBOARDING.md) - stable model, boundaries, and source map.
2. [Current state](status/current-state.md) - current implementation and experiment snapshot.
3. [`TASK.md`](../TASK.md) - accepted objective, active work, and next falsifiable rung.
4. [Reading profiles](READING_PROFILES.md) - choose the smallest task-specific context pack.

Do not automatically read all design docs, engineering docs, historical status
logs, old experiments, raw run roots, or source trees. Load them through the
relevant profile and verify live process state directly when the task requires
it. A dated report never overrides the current handoff or current source.

## Directory Contract

- `../design/`: architecture and design-source documents. V3 stays at the root; active module contracts live under `../design/v0.5/`; v0.4 sources remain historical/problem context for the current runtime.
- `status/`: current project state. Keep this small and current.
- `engineering/`: code maps and agentic-proposal engineering references.
- `planning/`: task manifests, worklogs, closeouts, and readiness plans.
- `experiments/`: post-run analysis and campaign interpretation documents.
- `audits/`: architecture, artifact, and evidence audits.
- `evidence/`: claim-to-artifact maps and evidence manifests.
- `operations/`: commands and operating procedures for campaigns.
- `reference/`: stable terminology, metrics, and modeling references.
- `roadmap/`: future-version planning.
- `archive/`: historical documents that are not the current operating source.

## Active Sources

### Status

- [Repository agent entry](../../AGENTS.md)
- [Current task and boundary](../TASK.md)
- [Agent onboarding](AGENT_ONBOARDING.md)
- [Reading profiles](READING_PROFILES.md)
- [Current v0.5 verification status](status/current-state.md)
- [v0.4 status history archive](status/v0.4-history.md)

### Design Sources

- [Architecture v3](../design/scion-architecture-v3.md)
- [Direct-runtime addendum](../design/scion-architecture-v3-v0.4-direct-runtime-addendum.md)
- [v0.5 detailed mechanism and acceptance](../design/v0.5/README.md)
- [v0.4 design index](../design/v0.4/README.md)
- [v0.4 design baseline](../design/v0.4/v0.4-design.md)
- [Algorithm design-space upgrade](../design/v0.4/v0.4-algorithm-design-space-upgrade.md)
- [Agentic proposal session design](../design/v0.4/v0.4-agentic-proposal-session-design.md)
- [CVRP research-surface design](../design/v0.4/v0.4-cvrp-research-surface-design.md)

### Engineering

- [Historical framework code map](engineering/framework-code-map/README.md) - use only as a locator and verify against current source.
- [Agentic proposal reference](engineering/agentic-proposal-reference/README.md)

### Planning

- [Stage review and accepted v0.4 closeout](planning/v0.4/v04-stage-review-and-v05-research-mechanism-proposal-20261114.md) - stage closure accepted November 15; original scientific acceptance partially met, CVRP retained improvement still open.
- [v0.5 research review and next P6 diagnostic](planning/v0.5/v05-research-review-and-p6-next-20261213.md)
- [v0.4 planning index](planning/v0.4/README.md)

Planning files are historical unless the current `TASK.md` explicitly adopts
one. They are not a second work queue.

### Experiments And Audits

- [v0.5 experiments and terminal records](experiments/v0.5/README.md)
- [v0.4 experiments index](experiments/v0.4/README.md)
- [v0.4 audits index](audits/v0.4/README.md)

### Evidence, Operations, Reference

- [Evidence manifest](evidence/manifest.md)
- [Scion 实验运行与留存](operations/experiment-runbook.zh.md)
- [Post-run analysis handoff](operations/postrun-analysis-handoff.md)
- [Historical experiment quick reference](operations/experiment-quickref.md)
- [Historical experiment baseline management](operations/experiment-baseline-management.md)
- [Metrics guide](reference/metrics-guide.md)
- [Glossary](reference/glossary.md)
- [MILP model](reference/milp-model.md)
- [MILP usage strategy](reference/milp-usage-strategy.md)
- [v1.0 roadmap](roadmap/v1.0-roadmap.md)

## Maintenance Rule

Keep `docs/` root small. New current-state updates go under `status/`; new
design sources go under `design/`; run interpretation goes under
`experiments/`; audits go under `audits/`; task execution notes go under
`planning/`. When a document stops being an operating source, move it into the
matching `archive/vX.Y/` directory or leave it in the dated experiment/audit
folder with a clear index entry. Do not copy live state into multiple entry
documents and do not add hashes, signatures, receipts, registries, or other
self-attestation machinery to documentation handoff.
