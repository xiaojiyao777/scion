# Scion v0.5 Continuous Algorithm Research Design

*Working branch: `codex/v0.5-dev` · Current as of: 2026-12-13 Beijing*

Follow [`../AGENTS.md`](../AGENTS.md) and
[`current-state.md`](docs/status/current-state.md) before acting.
[Architecture V3](design/scion-architecture-v3.md) is the sole architecture
source; the [direct-runtime addendum](design/scion-architecture-v3-v0.4-direct-runtime-addendum.md)
describes current implementation. The
[stage review](docs/planning/v0.4/v04-stage-review-and-v05-research-mechanism-proposal-20261114.md)
records the accepted v0.4 stage closeout and its evidence. The
[v0.5 design](design/v0.5/README.md) specifies the mechanism and acceptance
contracts; implementation progress is below, and it is not a second authority.

## Objective and priority

Scion should enable its own agent to conduct sustained combinatorial algorithm
research and produce independently retained complete-solver improvements.
This includes acquiring evidence, testing explanations, revising conclusions and
continuing research; formal acceptance remains deterministic and independent.

The November 14 user request prioritizes a stage retrospective and deep mechanism
review over continuing the support-patch / experiment / analysis cycle. On
November 15 the user explicitly accepts this direction:

> 让 agent 围绕一个持续的算法问题，自主观察、实验、修正解释，再提交正式 H/C。

The November 15 requests accept the stage-closeout standard, retain the CVRP
scientific objective and begin detailed v0.5 mechanism/acceptance design. The
earlier publication request explicitly authorized committing the documentation, tagging
`v0.4`, integrating into the default branch and pushing, then entering v0.5.
The closeout commit `eb339d32`, annotated tag `v0.4` and `master` merge `6befa390`
are now published to origin. The remote default is `master` (there is no `main`
or `mian`). Active development has moved to `codex/v0.5-dev`, created from that
merge. v0.5 is formally the active design/development stage; its specific new
interfaces are being implemented module by module. The preceding November 15 request
explicitly authorizes P5b: freeze actual source/model/formal data/run configuration,
check the declared budgets/stops, then launch the fixed eight-slot real-provider
matrix and retain all failures, no-candidate and no-benefit outcomes. This supersedes
the preceding engineering-only launch restriction for this P5b matrix; it does not
authorize R27, extra repeats or E3/E4 confirmation.
The subsequent “继续推进吧” led to [P5c](design/v0.5/v0.5-p5c-question-session-and-materials.md).
A/B implemented test-material readback and actual test-source retention with their
failed regression records preserved. The preceding November 21 request explicitly
authorized P5c C: first specify continuing-question context, stop semantics,
interfaces/permissions/failure routes and adopt the necessary V3 lifecycle extension;
then implement and validate Q11–Q15 without changing veto, ready or scientific
boundaries. That extension was written into V3 before implementation. A later
request froze P5d, followed by explicit authorization to run the eight slots
under the registered stop rules. The terminal record appears below.

Keep two statuses separate:

- **Scientific objective:** Warehouse retained improvement is accepted; CVRP
  retained improvement remains unconfirmed. Original v0.4 scientific acceptance
  is not complete or relabeled as passed.
- **Framework evolution:** assess the current mechanism and design the next
  version without waiting indefinitely for a positive CVRP result. v0.5 must
  represent a reviewable capability change and evaluation, not a claim that
  the old unmet target has been satisfied.

## Accepted v0.4 stage closeout

The milestone accepted from section 8 of the
[stage review](docs/planning/v0.4/v04-stage-review-and-v05-research-mechanism-proposal-20261114.md)
is a cross-problem research foundation demonstrated through substantive algorithm
work, continuous verified source, trustworthy scientific decisions and an explicit
account of its effectiveness and limits. It has five evidence conditions:
generic trusted execution; real sustained algorithm work; resolved scientific
outcome reporting; usable source/input/evidence handoff; and a distinct testable
next-version question. The evidence mapping is kept in that report.

**v0.4 mechanism stage is closed; original scientific success acceptance is
partially met.** Warehouse retained improvement is accepted; CVRP retained
improvement is unconfirmed and carried forward. The user explicitly accepted
this stage decision; the original scientific criterion has not been rewritten.
No further R27 is required for closure. v0.5 is in staged implementation, without
empirical research-effect acceptance. The annotated `v0.4` tag records the mechanism-stage
closeout and the unmet CVRP goal. Integration and the new development branch do
not themselves change the existing v0.4 direct-v3 runtime.

## Completed stage review

- [x] Read canonical entry, V3/addendum and relevant design/source evidence;
  verify live checkout and carrier state.
- [x] Audit [R26 terminal evidence](docs/experiments/v0.4/v04-cvrp-r26-scope-and-net-benefit-autonomous-postrun-20261114.md):
  completed October 29 14:30:25 Beijing, 12 screening stages, nine evaluated
  candidates, 324 valid pairs, 162 successful calls, no held-out/promotion.
  All aggregate stage medians are zero; preserve one additional Code abandonment.
- [x] Preserve positive research findings: nonempty real cache reuse and real
  changed-path gain/retention witnesses now exist; these do not prove net gain.
  No observed source-delivery/provider/best-return defect explains R26.
- [x] Publish the cross-problem stage review separating execution correctness,
  research capability/efficiency and retained algorithm improvement. Warehouse
  status is inherited from accepted reports, not reaudited historical raw runs.
- [x] Identify source-supported gaps: H cannot acquire new runtime observations;
  C execution mainly yields pass/fail; research materials have weaker continuity
  than source; cumulative formal comparisons do not isolate each patch's cause.
- [x] Define a minimal v0.5 proposal and falsifiable assessment without changing
  production code or scientific gates.
- [x] Replace accumulated status/task chronology with current facts and priorities.
  Historical P0–P23 work remains in Git at `c82b77ef` and dated experiment docs.
- [x] Record the November 15 accepted research direction and finite milestones,
  then the user's explicit v0.4 stage-closeout decision, preserving the unmet
  original scientific success criterion.
- [x] Write the [detailed mechanism](design/v0.5/v0.5-continuous-algorithm-research-design.md):
  question/branch/attempt/campaign roles, isolated subject/analysis observations,
  current-attempt H→C handoff, persistent ordinary materials, source retention,
  limits/failures and prospective architecture changes.
- [x] Write [acceptance and comparison design](design/v0.5/v0.5-research-mechanism-acceptance.md):
  engineering, real research process, mechanism effect and independent algorithm
  benefit; A/B/C contrasts and all parameters to freeze before launch.
- [x] Route active design to v0.5 and mark the June Evidence Uplift roadmap
  superseded; do not restore its old closeout prerequisites or governance plans.
- [x] Commit the stage review/R26 audit/v0.5 design, publish annotated `v0.4`,
  merge `v0.4-dev` into remote-default `master`, and establish `codex/v0.5-dev`.
  The tag marks stage closure with the original CVRP scientific goal still open.

## Next falsifiable framework question

The latest request requires design-first progression, module-by-module
implementation/validation, and an explicit check against the original V3 blueprint.
The [V3 alignment and module plan](design/v0.5/v0.5-v3-alignment-and-module-plan.md)
finds the research goal and decision boundaries aligned, but identified gaps in
execution/exposure contracts, failure routing and evaluation specifications.
P0/P1 now detail the first two; later empirical specifications remain open. The
original D/O/M/E outline has been expanded into concrete module contracts.

Active module progress (definitions and dependencies are in that design; this is
the sole execution checklist):

- [x] Review V3/addendum and v0.5 design completeness; map boundary changes and
  strengthen acceptance, including the actual bundled B−A estimand.
- [x] P0 design: specify concrete schemas, permissions, H→C export timing,
  resource/error routing, C01–C12 cases and exact proposed V3 extension text in
  the [interface contract](design/v0.5/v0.5-p0-interface-and-boundary-contract.md).
- [x] P1 design: specify optional provider and isolated runner/checker protocols,
  CVRP/Warehouse input/argument schemas, actual-source/config binding and
  P1-01–14 cases in the [problem execution contract](design/v0.5/v0.5-p1-public-problem-execution.md).
- [x] P0 boundary adoption: synchronize the explicitly requested extension in V3
  and clarify the v0.4-only scope of the addendum. No scientific gate changes.
- [x] P1a: implement pure provider/descriptor contracts, optional adapter factories,
  bounded strict JSON and problem-owned CVRP/Warehouse validators. The resolver is
  not connected to campaign execution at that stage; real closure and observe-envelope
  checks were deferred to P1b/P2/P3 below. Stage focused checks: 93 passed; non-slow regression:
  2805 passed / 1 skipped (collection preceded final descriptor refinements,
  which the focused checks cover).
- [x] P1b: real CVRP/Warehouse runner/checker entrypoints, selected source/config
  binding, independent frozen recomputation and no fallback substitution, tested
  through P2 isolation. H/C dispatch integration is implemented in P3 below.
- [x] P2 backend: concrete isolation design, exact public closure, single-process
  execution, aggregate reservation/actual accounting, captured materials and byte
  paging/search; S01–S12 execution cases and 100 final focused checks pass. Full regression
  result is tracked in current-state. This does not mark the whole O slice complete.
- [x] P3: write the [session/permission contract](design/v0.5/v0.5-p3-session-permissions-and-handoff.md),
  integrate optional H/C observation, actual Protocol file exclusions, safe material
  projections, explicit immutable H handoff after Contract, C draft preflight/config
  binding and typed outer failures. Both problem packages pass scripted-provider
  real outer-chain tests, including H Contract rejection and unchanged falsifier
  veto. O is engineering-integrated behind explicit opt-in. Empirical outcomes
  are tracked below.
  Focused/full verification scope is recorded in current-state.
- [x] P4: [design contract](design/v0.5/v0.5-p4-material-continuity.md) and V3 extension
  written before implementation. Independent O/M switches, H-only closed-session
  corpus, atomic public export/import, complete private source retention and safe
  projections are implemented. Cleanup faults preserve Decision and old bytes.
  Non-slow regression: 2941 passed / 1 skipped; final focused checks: 253 passed,
  including a final imported-script encoding refinement after full-suite collection.
  M engineering acceptance does not satisfy E2 material-use or E3/E4 effect/algorithm acceptance.
- [x] P5a: write the [process-assessment contract](design/v0.5/v0.5-p5-process-assessment.md)
  before implementation; six problem-owned public diagnoses and separate evaluator
  answers, two open-solver slots, explicit resources/stops, two-reviewer rubric,
  complete-run reporting and V3 alignment. Implement public-only export and offline
  citation/coverage review; real isolated checkers verify all 12 reference solutions,
  and both actual solvers execute diagnostic inputs. Focused checks: 74 passed
  (61 P5 cases plus 13 existing research-input cases). No production assessment gate.
- [x] P5b execution/report: freeze the actual source/model/data/configuration in
  the [preregistration](docs/experiments/v0.5/v05-p5b-process-study-preregistration-20261115.md)
  and dispose of all eight authorized slots: seven completed their formal targets;
  warehouse-02 stopped at 48 calls before evaluation. Total 298 calls, 214 valid
  pair rows / no failed pairs, all champions v1. CVRP open failed screening;
  Warehouse open passed validation but failed frozen with unclear evidence.
  The [process/results report](docs/experiments/v0.5/v05-p5b-process-study-postrun-20261115.md)
  retains failures, costs, original byte citations and one non-blinded review per slot.
- [x] Settle the P5b capability assessment. This batch did not satisfy E2. No observe
  calls and no cross-attempt material reads occurred. Legacy formal-history use
  supports a bounded revision trajectory in the original assessment. Both initial
  reviews are preserved with two disagreements.
- [x] P5c design: specify automatic C test-material readback, exact safe feedback,
  draft versus actual test-source capture, phase/import permissions, persistence
  failures, resource accounting and Q01–Q15. Keep the current falsifier veto;
  separately draft a typed investigation conclusion with explicit V3 differences.
- [x] P5c A: implement request/script/draft/bounded-result readback; Q01–Q07 and
  related focused checks pass (203 tests), as do 128 development/diagnostic/material
  regressions. Veto/ready order is preserved; historical A capture remains request_only.
  Full non-slow result is 3036 passed / 1 skipped / 1 failed: an unchanged timed
  CVRP public-example assertion, passing alone and in the 128-test follow-up.
  Preserve that qualification; full regression was not all green. Details are in
  [current state](docs/status/current-state.md), not an implicit exemption or E2 pass.
- [x] P5c B implementation: retain the actual prepared scratch before probe and
  host-check stages; separate private copies from safe public projections and
  publish through existing P4 continuity. Q08–Q10: 17 cases pass; Q15 both real
  problem outer chains pass. Failed-falsifier veto and ready remain unchanged.
  Full non-slow regression: 3054 passed / 1 skipped (641.30 s). Prior failures
  and fixture corrections remain documented in current-state; E2 stays open.
- [x] P5c C design/adoption: freeze the explicit investigation intent, H-only
  conclusion, zero-formal mode, shared limits, material permissions and terminal
  fault precedence in P5c §5–7 and V3 before implementation.
- [x] P5c C implementation: continuing-question context, bounded conclusion notes,
  typed zero-formal outcome, CLI/API intent and formal ceiling, preserved heads/
  Decisions/pending work, no resume. Q11–Q15 focused checks cover both real problem
  runtimes; default formal mode, veto/ready and scientific boundaries are unchanged.
  Final non-slow regression: 3114 passed / 1 skipped (784.60 s), including all
  52 C cases. Development failures and deliberately interrupted earlier test runs
  remain recorded in current-state alongside the existing A/B failure evidence.
- [x] P5d E2 prospective design and offline freeze. Eight sets of CLI/closure checks,
  six verified diagnostic references and two disposable fresh-import readbacks.
- [x] P5d batch closed under the frozen authentication stop. One real H request reached the proxy. All eight slots have dispositions.
- [x] Two independent AI reviews cover all eight P5d slots. The five ratings on the
  started slot agree, and all 91 cited byte ranges match their originals.
- [x] Publish completed v0.5 mechanisms, tests and the first P5d experiment
  archive in `e7eb50c5` on `codex/v0.5-dev`.
- [x] Freeze and start the separately authorized eight-slot E2 follow-up under
  the original budget and rubric after checking the generation route.
  [Follow-up plan and live record](docs/experiments/v0.5/v05-p5d-e2-followup-20261121.md)
- [x] Complete the P5b independent second review and retain two disagreements.
  [Review supplement](docs/experiments/v0.5/v05-p5b-process-study-postrun-20261115.md#2026-11-21-补充独立第二评审)
- [x] Specify remaining P5, P6 and P7 with independent Astra design review before
  implementation. P6 uses a common four-round formal target. P7 freezes its
  confirmation Protocol and case exposure separately.
- [x] Implement the first offline review, comparison-planning and confirmation
  audit tools. Validate with 134 focused tests, two-problem scripted CLI H
  checks across the P6 arms, and two-problem fixed-funnel `--check` on previously
  exposed fixtures.
- [x] Close the E2 follow-up and complete independent double review. All eight
  slots are terminal. The two imported-material trajectories are supported.
  [Follow-up results](docs/experiments/v0.5/v05-p5d-e2-followup-postrun-20261121.md)
- [x] Review both open-question traces and prepare a four-slot zero/four formal
  capacity diagnosis. Astra checked the comparison, stage exposure, resource
  envelope and review unit. All four exact configurations passed the provider-free
  CLI subject/checker preflight. [P5 diagnosis design and plan](design/v0.5/v0.5-p5-e2-open-diagnosis.md)
- [x] Run the four real-provider diagnosis slots under 384 calls and a three-hour
  batch cap. Close all four dispositions and complete independent double review.
  The batch used 173 calls, with one rejected local observation request and no
  provider errors or unstarted slot. Both reviews found no complete measurement,
  explanation revision and changed next action. [Diagnosis postrun](docs/experiments/v0.5/v05-p5-e2-open-diagnosis-postrun-20261122.md)
- [x] Connect P6 to P7 through an offline all-assignment handoff. Preserve
  missing references and pre-interruption promotion evidence separately from
  P6 reviews. Audit P7 source bytes, known case exposure and missing evidence
  using native stage records and ordinary file paths.
- [x] Exercise P6's A/B/C settings through the real CLI on both problem
  fixtures with scripted H/C. Check the common first formal stage, exact-draft
  veto and ready behavior, real public runner/checker output, and the expected
  difference in closed-session material access. Draft the six-task public pilot
  pool and replay the 24-row assignment offline.
  [Arm checks](scion/tests/test_p6_research_arms.py) · [Pilot draft](design/v0.5/v0.5-p6-public-pilot-preparation.md)
- [x] Extend P6 offline acceptance with independent-review byte checks, shared
  public-question and per-slot evidence boundaries, and per-slot resource
  reconciliation. Retain unknown costs, failed and unstarted assignments.
- [x] Extend P7 offline acceptance with frozen campaign binding, native
  promotion-chain and baseline checks, metric recomputation, and cross-problem
  fixed-funnel preflight. Actual confirmation retains its separate inputs and
  evidence requirements.
- [x] Re-run the two timed scripted CLI arm cases after the live P5 batch. Check
  all three P6 public execution caps and require matching archived reviews in
  the analysis CLI. Reconcile P7's completed funnel with the original canary,
  Protocol gates, Decisions and comparator failure evidence.
- [x] Push the preceding diagnosis and offline acceptance commits through
  `87414f0d` to `origin/codex/v0.5-dev`.
- [x] Review the Warehouse observation rejection independently and implement
  shared mode-specific reservation bounds and per-field preflight feedback.
  Verify deliberate recovery through the real CLI with a scripted H and real
  isolated subject/checker. [Observation contract](design/v0.5/v0.5-p5-e2-observation-reservation.md)
- [x] Freeze the one-slot Warehouse verification at `dd347498` after focused
  offline acceptance. Cap at 36 calls, 1,200 seconds and zero formal stages.
  Preserve explicit pre-run judgment, delivered measurement, changed explanation
  and observed follow-on action in both reviews.
  [Verification and preflight](design/v0.5/v0.5-p5-e2-observation-recovery-verification.md)
- [x] Freeze the P6 public pilot at the same runtime revision for all arms.
  Validate the 24 actual CLI configurations, exposure, paired arm projection,
  eight public subject/checker cases, aggregate limits and stop policy.
  [Frozen public pilot](docs/experiments/v0.5/v05-p6-public-pilot-freeze-20261122.md)
- [x] Execute and independently review the frozen Warehouse single slot.
  The agent completed one subject/checker pair and read its result. Both reviews
  agree that the result confirmed the prior explanation, with no changed next
  research action. All 36 calls returned and the native terminal was the call
  cap. [Warehouse postrun](docs/experiments/v0.5/v05-p5-e2-observation-recovery-postrun-20261201.md)
- [x] Verify the serial pilot carrier offline against frozen r2. Exercise shared
  stop handling, row-level dispositions and original artifact preservation.
  Collect the original per-row E2 handoff, with each preregistered batch and
  its evidence gaps retained separately. [Pilot freeze and carrier](docs/experiments/v0.5/v05-p6-public-pilot-freeze-20261122.md)
- [x] Audit known P7 case exposure and preserve per-case ledgers compatible
  with the native P7 auditor. The triage enrolled zero independent cases.
  [Population audit](docs/experiments/v0.5/v05-p7-population-audit-20261201.md)
- [x] Freeze and launch the next eight-slot E2 matrix. Keep both material
  import chains and extend the open-question session window for post-measurement
  research within the fixed 672-call, seven-hour batch.
  [Continuation preregistration](docs/experiments/v0.5/v05-p5-e2-research-continuation-20261201.md)
- [x] Complete the December 1 eight-slot continuation batch and independently
  reconcile both reviews with original evidence. All eight slots terminated.
  Both open slots omitted public observation and no complete revision chain
  was witnessed. [Continuation postrun](docs/experiments/v0.5/v05-p5-e2-research-continuation-postrun-20261201.md)
- [x] Implement the investigation H role wording at `b110b6b5`. Verify the
  paired request projections and focused lifecycle tests across both candidate
  modes, formal capacities and observation settings.
  [Investigation role design](design/v0.5/v0.5-p5-investigation-role-design.md)
- [x] Freeze both role conditions, four paired CLI slots, their budgets and
  the shared public inputs. Verify the real CLI request projections with a
  scripted provider and queue the serial handoff from the P6 pilot.
  [Role preregistration](docs/experiments/v0.5/v05-p5-investigation-role-preregistration-20261201.md)
- [x] Recover the role comparison from generated pytest cache contamination.
  Preserve the blocked attempt, repeat timed tests in a disposable copy,
  confirm all four solver/checker readbacks and verify first real dispatch.
  [Role recovery](docs/experiments/v0.5/v05-p5-investigation-role-preregistration-20261201.md#12-月-2-日首次接续阻塞与恢复)
- [x] Settle the four-slot role comparison and reconcile its independent
  reviews. Revised CVRP establishes an autonomous checked measurement in the
  paired study. The original E2 requires a new same-batch demonstration.
  [Role postrun](docs/experiments/v0.5/v05-p5-investigation-role-postrun-20261202.md)
- [x] Freeze, preflight and start one prospective eight-slot batch with the
  revised investigation role and the original limits and rubric. Keep two
  authentic material import chains and scope the Warehouse open question to
  actual full-solver behavior.
  [E2 role preregistration](docs/experiments/v0.5/v05-p5-e2-role-completion-preregistration-20261203.md)
- [x] E2 empirical capability acceptance. On December 3 both reviews support
  six diagnostics, both full-solver open investigations, the same causal O chain
  in Warehouse and three conditional M reuses in the same eight-slot batch.
  Six slots actively concluded with formal choice available. Keep the CVRP
  revision disagreement and native no-candidate dispositions.
  [P5 E2 postrun](docs/experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md)
- [x] Start the authorized frozen public P6 pilot after P5 process exit. Retain
  native launch and first successful generation evidence.
  [P6 handoff](docs/experiments/v0.5/v05-p6-public-pilot-freeze-20261122.md#12-月-1-日运行交接)
- [x] Settle all 24 public pilot dispositions, reconcile both independent
  reviews against original bytes and archive the conservative sample planning
  result. [P6 pilot postrun](docs/experiments/v0.5/v05-p6-public-pilot-postrun-20261202.md)
- [x] Check the 12-task formal P6 draft, refresh prior case exposure and
  rehearse allocation costs and the P7 handoff without provider or solver runs.
  [Formal readiness draft](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md)
- [x] Add actual E2 public case and delivery evidence to the P6/P7 exposure
  inventory, preserving the pre-run draft. Check the draft questions and
  embedded examples against the updated ledger.
  [Post-E2 exposure refresh](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#e2-结束后的曝光更新)
- [x] Select `gpt-6.2-sol/high` for upcoming experiments and verify the
  configured proxy catalogue. Exercise all 12 draft formal tasks through
  the native first-H renderer in each arm against the previous runtime.
  [Model selection and renderer check](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#62-sol-的运行准备)
- [x] Rehearse the complete 6.2 Sol pilot configuration, run carrier, blinded
  review packet and semantic reconciliation on the updated runtime and tools.
  [Integrated offline rehearsal](/home/clawd/research/scion-experiments/v05-p6-public-pilot-sol62-rehearsal-20261203/operator/rehearsal-validation.json)
- [x] Launch the authorized 24-slot same-model 6.2 Sol pilot and verify
  its first real H. [6.2 pilot execution](docs/experiments/v0.5/v05-p6-public-pilot-sol62-20261203.md)
- [x] Settle all 24 same-model pilot executions and retain the original
  costs, typed stops and blinded packet.
  [6.2 pilot terminal](docs/experiments/v0.5/v05-p6-public-pilot-sol62-20261203.md#批次终态)
- [x] Complete the independent review and original-byte reconciliation.
  The separate 6.2 Sol pilot supports 19 slots across both reviews; five
  retain different cited ranges. The 25-blocks-per-stratum plan remains a
  conservative upper bound. [6.2 dual review and sizing](docs/experiments/v0.5/v05-p6-public-pilot-sol62-20261203.md#独立双评与样本规划)
- [x] Recompute the original formal P6 sizing range and exercise all nine
  native allocation and P7 handoff shapes with 12 draft tasks and provisional
  seeds. [Sizing and preallocation exercise](/home/clawd/research/scion-experiments/v05-p6-formal-sizing-20261203/sizing-and-preallocation.json)
- [x] Freeze formal P6 scientific inputs at 25 blocks per stratum using the
  original conservative sizing rule. Verify the ordered 300-row allocation,
  retained unknowns, resource caps and six P7 preallocations without dispatch.
  [Formal freeze and retention](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#正式分配与留存预检)
- [x] Freeze guarded serial storage admission on the actual host. Recheck
  CLI projections, panel disjointness and the provider route under the final
  paths. Launch the 300-slot formal P6 allocation.
  [Formal deployment](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#当前主机的正式部署)
- [x] Reconcile the formal P6 terminal ledger with all 300 allocated rows.
  Record the shared provider authentication stop after 120 starts and retain
  the 180 unstarted rows. [Terminal record](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#正式-p6-停批与后续证据)
- [x] Lock both independent original reviews and run native byte, semantic
  and paired-analysis checks. Preserve both incomplete E3 contrasts, review
  disagreements and all 300 original denominator rows.
  [Formal review](docs/planning/v0.5/v05-p6-p7-formal-readiness-draft-20261203.md#后续正式验证准备)
- [x] Freeze and launch a separate formal P6 study under the original precision
  criterion. Verify the CVRP baseline, 72 absolute formal cases and guarded
  serial storage before generation.
  [New formal preregistration and launch](docs/experiments/v0.5/v05-p6-formal-replication-preregistration-20261208.md)
- [x] Reconcile 300 dispositions after the second formal batch stopped on the
  storage floor. Preserve 222 starts, 78 unstarted slots and both incomplete E3
  contrasts. Audit the 8,766 case-side resolutions and the proxy failure interval.
  [Replication terminal and repair](docs/experiments/v0.5/v05-p6-replication-postrun-20261212.md)
- [x] Fix repeated publication of historical public inputs and add an explicit
  shared proxy hold. Exercise both problems for 192 consecutive failures and
  replay serial stop and retention with missing traces. Recompute storage needs
  using 65 pre-incident blocks and document a prospective validation plan.
- [ ] Check sustained provider capacity and retained storage before a separate
  freeze. A new allocation is pending. Keep the original precision criterion,
  double review and independent confirmation requirements.
- [x] Lock independent reviews of the stopped replication. Verify 3,000
  citations, reconcile 136 shared spans and report 135 joint conclusions,
  41 disputes, failed arm masking and two incomplete contrasts.
  [Replication assessment](docs/experiments/v0.5/v05-p6-replication-postrun-20261212.md#双评与主终点)
- [x] Recheck all 300 handoff rows and actual exposure evaluator-side. Verify 75
  native promotions including three before local resource stops. Only Warehouse
  slots 11 and 12 have reserved nominations. Historical gaps remain unresolved.
  [Replication handoff](docs/experiments/v0.5/v05-p6-replication-postrun-20261212.md#正式晋升与-p7-交接复核)
- [x] Cold-store the generated review packet, restore all 150,928 files and
  repeat the native audit. Rehearse lossless compression of 1,495 incident
  files. Keep all 9,492 original traces online under the frozen policy.
- [x] Freeze P7's independent synthetic populations, disjoint panels and
  confirmation allocation rule. Check each problem's native fixed-funnel CLI.
  [Private panel freeze](docs/experiments/v0.5/v05-p7-private-confirmation-freeze-20261201.md)
- [x] Audit planned and actual case exposure together, including planned
  exposure in unstarted P6 rows and missing declared records.
  [P7 exposure audit](design/v0.5/v0.5-p7-independent-confirmation-design.md#4-证据复算与状态)
- [x] Recheck both P7 panels evaluator-side against the refreshed exposure
  and planned question inventory. Record actual solver workdirs in private
  stage metrics so external-case stages can bind the evaluated source.
  [P7 evaluated source](design/v0.5/v0.5-p7-independent-confirmation-design.md#5-阶段交付与离线验收)
- [x] Audit the two original Warehouse proposals under the frozen P7 rule and
  exercise fixed-driver compatibility for the exact original source trees.
- [ ] P7: resolve the 268 historical actual-input gaps under the original case
  independence rule or retain the unverified disposition. Independently assess
  eligible complete solvers and report stage conclusions.
  [P7 design](design/v0.5/v0.5-p7-independent-confirmation-design.md)

P5 task/rubric design and offline tooling are now concrete. The
[task/config package](experiments/v0.5/p5/README.md) freezes a bounded feasibility
matrix, not an E3 sample size; its actual P5b execution is separately recorded above.
The first authorized P5d invocation used the frozen source, model policy and inputs.
Its first H request received HTTP 401 before any agent action. The batch stopped
with one provider failure and seven unstarted slots, including both 01→03 imports
and both open questions. There is no autonomous O, M, revision or conclusion
trajectory to score positively. The separately commissioned follow-up used the verified local proxy credential
and settled all eight slots. Its independent reviews support conditional material
reuse and two bounded investigations. That batch fell short of E2. The December 3
batch satisfies the original contract on its own evidence. [P5d postrun](docs/experiments/v0.5/v05-p5d-e2-postrun-20261121.md) · [E2 acceptance](docs/experiments/v0.5/v05-p5-e2-role-completion-postrun-20261203.md)

Scientific CVRP retained superiority remains open, and the P5 external confirmation
allowance is zero.
P3 uses one shared backend per fresh campaign. `--public-research` supplies the
strict opt-in/budget JSON alongside `--code-research-limits`; disabled behavior is
unchanged. M adds H-only material continuity and `--research-materials` fresh import;
M-only permits material actions but disables observe. The authorized P5b matrix is
now terminal; O tests do not count as retained solver improvement.
P0/P1 design examples were
checked against frozen models/oracle (CVRP distances 12/14; Warehouse cost 800),
without a solver/provider run; these reference checks do not validate execution.

**Does safe public measurement before submission improve the agent's ability to
diagnose an algorithm, reject incorrect explanations and choose useful research
actions under comparable resources?**

The research direction, v0.4 closeout and explicit V3 public-research extension
are accepted. P1b/P2/P3/P4/P5a engineering checks use public fixtures and existing outer-chain test inputs;
the subsequent explicit P5b request authorizes this fixed real-provider budget.
The P0–P7 sequence above replaces
the earlier coarse implementation list. O includes observation, current-attempt
materials and H→C handoff; B−A measures that bundle. C−B isolates the additional
cross-attempt material exposure. Neither contrast changes scientific gates,
chooses an executable head through notes or restores a terminal campaign.

Slice E and scientific success are separate. A valid completed negative or
uncertain matrix can support stage closure; it cannot satisfy a positive
mechanism-effect or retained-improvement claim. Missing launch parameter values
are explicitly tracked in the acceptance design, not silently defaulted.

Do not bundle a new model, more branches, larger budgets, multiple agents and
new tools into one comparison and attribute success to a single mechanism.
Research-quality assessment is framework-development evaluation, not a new
production candidate gate. Useful negative research does not by itself satisfy
the retained-improvement objective.

## Scientific work remaining open

- [ ] Establish CVRP complete-solver advantage under its declared Protocol,
  including independent retention against the explicitly named baseline.
  Distinguish unchanged B0, constructor-repaired B0-fixed and local C3 contrasts.
- [ ] Assess framework research effectiveness with repeated campaigns and
  resource/uncertainty reporting. One promotion, better self-tests or a long
  transcript does not prove a general mechanism's superiority.

R24–R26 compare against complete R22 C3. Known screening cases are adaptive;
expanded stages rerun initial cells; ordinary evaluation is champion-first.
Do not pool repeats, remove losses, extend after seeing outcomes or turn private
later-stage evidence into public input. All prior terminals stay terminal.
The explicitly authorized P5b matrix is now terminal; no fixed confirmation
or additional autonomous matrix is authorized by this step.

## Boundaries for subsequent work

- Core remains problem-neutral. Algorithms, objective/feasibility semantics,
  public development inputs, surfaces and telemetry stay problem-owned.
  Do not extend generic `OperatorConfig`/operator-pool schema debt.
- LLM observations, plans, notes, H/C remain tainted; they cannot write Protocol
  results, Safe Features, branch/champion state or promotion decisions.
- Preserve Contract, Verification, paired Protocol, held-out isolation,
  feasibility/objective checks and deterministic Decision. Novelty, preferred
  mechanisms, prose quality and telemetry completeness are not extra gates.
- Preserve complete verified source continuation and exact candidate reuse.
  Parent/ablation comparisons require actual saved complete source copies;
  no executable reconstruction from historical patches or automatic sibling merge.
- Public observations need safety preflight and isolation. Negative measurement
  does not affect Decision and cannot clear an exact-patch failed-falsifier veto.
  Exported H/C cannot be repaired, replayed or silently rebound.
- Ordinary completed materials can carry research across fresh attempts;
  they do not resume old mutable branch/provider/stage state. Complete safe
  evidence stays retrievable, without silent truncation, top-k or summary replacement.
- Explicit operational limits and charged typed transient redispatch remain
  separate from scientific quality. Usage-quota exhaustion remains terminal.
- No Trust/Hash authority, identity, leases, signing, registration, receipts,
  duplicate closure, distribution, deployment, packaging, build or service work.

## Verification and handoff

November 14 entry: clean `c82b77ef`, equal to local `origin/v0.4-dev`.
November 15 publication: `eb339d32` commits the preceding documentation plus
README/handoff updates and is the annotated `v0.4` target. `6befa390` merges it
into `master`; its tree exactly equals the tag tree. Both branches and the tag
were pushed atomically to origin. `codex/v0.5-dev` starts from this merge; its
initial changes only update the active development handoff. No history was rewritten.
November 14 artifact/source calculations, November 15 source/design reviews and
document-link/diff checks support the review and design (405 local links checked
before tagging). No new runtime suite,
provider call, solver run or scientific experiment is claimed. Git publication
is a subsequent handoff action, separate from the earlier read-only review.
R26 audit limits include no fresh bootstrap rerun or full public/private context
projection audit; consult its postrun before extending any claim.

Historical v0.4 shared-runtime full suite: P16 at `6380a59e`, 2678 passed /
1 skipped. R26 prelaunch: 142 focused regressions plus optional-example checks.
Current v0.5 focused/full results are recorded in [current state](docs/status/current-state.md).
For later tests use `env PYTHONPATH=scion:. /home/clawd/miniconda3/envs/claw/bin/python`
from the repository root. Shared-boundary changes need suitable focused/full
regression and a prospective independent problem control; ordinary CVRP-only
research does not make Warehouse a permanent prerequisite.

Evidence: [current state](docs/status/current-state.md),
[stage review](docs/planning/v0.4/v04-stage-review-and-v05-research-mechanism-proposal-20261114.md),
[v0.5 design and acceptance](design/v0.5/README.md),
[R26 audit](docs/experiments/v0.4/v04-cvrp-r26-scope-and-net-benefit-autonomous-postrun-20261114.md),
[experiment index](docs/experiments/v0.4/README.md).
