"""Post-measurement, zero-execution check of the existing C draft preparation path."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scion.config.split_manifest import SplitManifest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.models import (
    ChampionState,
    HypothesisProposal,
    PatchFileChange,
    PatchProposal,
)
from scion.core.workspace_service import WorkspaceService
from scion.observation.config import load_public_research
from scion.observation.controller import compose_public_research
from scion.observation.source import ObservationError
from scion.problem.loader import load_problem_adapter, load_problem_spec_v1_from_yaml
from scion.runtime.pool_manager import read_registry
from scion.runtime.workspace import WorkspaceMaterializer
from scion.verification.development import development_safety_preflight_failure
from tools.p6_material_reuse import load, require

BASE = Path("/home/clawd/research/scion-experiments")
B = BASE / "v05-p6-focus-b-sol62-20261213"
OUT = BASE / "v05-p6-delivery-offline-20261214"


def code(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.py")}


def check(key, work, *, omit_route_log=False):
    if key == "cv":
        problem, locus, control, trial = "cvrp", "solver_design", "R", "T"
        primary, other = "policies/baseline_modules/scheduler.py", "policies/baseline_algorithm.py"
        additions = ["policies/baseline_modules/tail.py"]
    else:
        problem, locus, control, trial = (
            "warehouse",
            "vehicle_level",
            "current-R-main",
            "current-T-main",
        )
        primary, other = "operators/destroy_rebuild.py", "operators/move_order.py"
        additions = []
    trees = OUT / key / "trees"
    original, modified = code(trees / control), code(trees / trial)
    require(
        set(modified) - set(original) == set(additions)
        and [p for p in original if original[p] != modified[p]] == [primary],
        "unexpected edits",
    )
    if omit_route_log:
        # Distinct, unmeasured diagnostic variant. Never write the timed trees.
        (tail,) = additions
        for fragment in (b"import json\n", b'"routes": json.dumps(initial), '):
            require(modified[tail].count(fragment) == 1, "route diagnostics drift")
            modified[tail] = modified[tail].replace(fragment, b"")
    patch = PatchProposal(
        primary,
        "modify",
        modified[primary].decode(),
        additional_changes=tuple(
            PatchFileChange(p, "create", modified[p].decode()) for p in additions
        ),
    )
    spec_path = B / "fixtures" / key / "current/problem-v1.yaml"
    spec = load_problem_spec_v1_from_yaml(spec_path)
    adapter = load_problem_adapter(spec)
    source = Path(spec.root_dir)
    inputs = B / "inputs" / problem
    materializer = WorkspaceMaterializer(str(work / "scratch"))
    # Warehouse uses the workspace registry. CVRP has no operator pool.
    sync = WorkspaceService(materializer, None, {}, None, lambda: ChampionState(1, {}, str(source)))
    ctrl = compose_public_research(
        configuration=load_public_research(B / "inputs/grouped.json"),
        adapter=adapter,
        problem_spec=adapter.spec,
        split_manifest=SplitManifest.from_yaml(inputs / "split.yaml"),
        source_root=source,
        initial_source_root=source,
        output_root=work / "public",
        code_research_limits=CodeResearchLimits(**load(B / "inputs/limits.json")),
        configuration_files=(
            spec_path,
            inputs / "split.yaml",
            inputs / "open-protocol.yaml",
            inputs / "seeds.yaml",
        ),
        materializer=materializer,
        sync_configuration=sync.sync_pool_registry,
    )

    def unchanged():
        require(
            all((source / p).read_bytes() == data for p, data in original.items())
            and not any((source / p).exists() for p in additions),
            "baseline changed",
        )

    def test_session(target):
        # Fixture for testing the C binding only. No H submitted or approved.
        return ctrl.open_session(
            phase="code",
            source_root=source,
            initial_source=True,
            approved_hypothesis=HypothesisProposal(
                "Offline binding check", locus, "modify", target
            ),
        )

    unchanged()
    try:
        with ctrl.selected_source(test_session(other), "draft", patch=patch):
            raise ValueError("mismatched target accepted")
    except ObservationError as exc:
        require(exc.reason_code == "H_BINDING_REJECTED", "wrong rejection")
    result = {"primary": primary, "creates": additions, "mismatch": "H_BINDING_REJECTED"}
    try:
        with ctrl.selected_source(test_session(primary), "draft", patch=patch) as draft:
            require(draft.root != source and code(draft.root) == modified, "draft content mismatch")
            require(draft.config == ctrl.initial_config, "source configuration drift")
            if key == "wh":
                registries = [
                    d / "registry.yaml"
                    for d in (source, trees / control, trees / trial, draft.root)
                ]
                pools = [list(read_registry(str(p)).items()) for p in registries]
                require(all(pool == pools[0] for pool in pools), "pool order or definition changed")
                result["registry_reserialized"] = (
                    registries[0].read_bytes() != registries[-1].read_bytes()
                )
            result["matched"] = "draft_prepared"
        require(not draft.root.exists(), "temporary draft remains")
    except ObservationError as exc:
        result["matched"] = exc.reason_code
        if not omit_route_log and exc.reason_code == "DRAFT_PREFLIGHT_REJECTED":
            failure = development_safety_preflight_failure(
                patch=patch, problem_spec=adapter.spec, candidate_workspace=str(trees / trial)
            )
            if failure:
                result["development_check"] = [failure.name, failure.file_path, failure.source_line]
    ctrl.active.close()
    require(
        not ctrl.failure_reason
        and not any(v for k, v in ctrl.service.usage.items() if k.startswith("started_")),
        "unexpected execution or retention failure",
    )
    unchanged()
    return result


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        results = {key: check(key, Path(tmp) / key) for key in ("cv", "wh")}
        results["cv_unmeasured_without_route_log"] = check(
            "cv", Path(tmp) / "no-log", omit_route_log=True
        )
    print(json.dumps(results, indent=2))
