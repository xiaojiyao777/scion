"""Temporary CLI campaigns with scripted conclusions. No model, evaluator or solver."""

import json
import shutil
import sys
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import loop_orders
import loop_study
import preview_loop as preview
import pytest
import yaml
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.material_prompt import HEADER
from scion.proposal.code_research_session import (
    CODE_RESEARCH_FINALIZE_TOOL,
    bind_code_research_turn_tool,
)
from scion.tests import test_cvrp_direct_outer_smoke as cv
from scion.tests import test_warehouse_direct_outer_smoke as wh
from scion.tests.test_public_research_sessions import (
    config,
    ctests,
    hypothesis,
    note,
    opened,
)
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import context


def _settings():
    limits = replace(
        config().budget,
        total_wall_seconds=900,
        total_cpu_seconds=600,
        max_subject_runs=48,
        max_analysis_runs=48,
        max_checker_runs=48,
        max_storage_bytes=2**30,
        max_source_bytes=64 * 1024**2,
        max_files_per_action=4000,
    )
    return asdict(
        config(
            budget=limits,
            research_materials_enabled=True,
            link_research_notes=True,
            group_source_rows=True,
        )
    )


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    root = tmp_path_factory.mktemp("preview")
    base = loop_study.h
    h = SimpleNamespace(
        PRIVATE=root / "private",
        OFFLINE=root / "offline",
        SOURCE=base.REPO,
        BUDGET=base.BUDGET,
        LOCAL=base.LOCAL,
        ARGS=base.ARGS,
        read=base.read,
        save=base.save,
        files=base.files,
        cases=loop_orders.cases,
        fixture=lambda key: root / "fixture" / key,
        original=lambda key: root / "prior" / key,
        library=lambda key: root / "library" / key,
    )
    h.PRIVATE.mkdir()
    h.save(root / "limits.json", asdict(CodeResearchLimits()))
    for arm in "ABCD":
        h.save(root / f"{arm}.json", loop_study.config(_settings(), arm))
    for key, case in h.cases().items():
        old = make_controller(root / "temporary" / key, warehouse=key == "wh")
        previous = opened(old)
        note(previous, "Old input only.")
        previous.close()
        shutil.copytree(old.continuity.root, h.original(key))
        shutil.copytree(h.original(key), h.library(key))
        h.save(h.OFFLINE / key / "input.json", case["instance"])
        problem = (wh if key == "wh" else cv)._problem_v1().model_dump(mode="json")
        fixture = h.fixture(key)
        tree = fixture / "tree"
        shutil.copytree(problem["root_dir"], tree, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(h.OFFLINE / key / "input.json", tree / base.base.FIXTURES[case["problem"]])
        problem["root_dir"] = str(tree)
        (fixture / "problem.yaml").write_text(yaml.safe_dump(problem))
        h.save(
            fixture / "question.json", {"current_question": case["question"], "observations": []}
        )
    rows = []
    for key, arm in loop_study.allocation():
        case, fixture = h.cases()[key], h.fixture(key)
        protocol = wh.FIXTURE_DIR if key == "wh" else cv.CONTROLLED_DIR
        ref = f"{key}-{arm}"
        path = str(root / "runs" / ref)
        prior = str(h.library(key)) if arm in "CD" else None
        args = [
            sys.executable,
            "-B",
            "-m",
            "scion.cli.main",
            "run",
            "--problem",
            str(fixture / "problem.yaml"),
            "--source-tree",
            str(fixture / "tree"),
            "--research-input",
            str(fixture / "question.json"),
            "--campaign-dir",
            path,
            "--public-research",
            str(root / f"{arm}.json"),
            "--run-intent",
            "investigation",
            "--code-research-limits",
            str(root / "limits.json"),
            "--provider-call-cap",
            "144",
            "--outer-hardwall-sec",
            "3600",
            "--formal-stage-limit",
            "1",
            "--provider-transient-retries",
            "0",
            "--seeds",
            str(protocol / "seed_ledger.yaml"),
            "--protocol",
            str(protocol / "protocol.yaml"),
            "--split",
            str(protocol / "split_manifest.yaml"),
        ]
        if prior:
            args.extend(["--research-materials", prior])
        args.append("--stop-on-proxy-unavailable")
        rows.append(
            {
                "pair": key,
                "problem": case["problem"],
                "question": case["question"],
                "arm": arm,
                "run_ref": ref,
                "imported": bool(prior),
                "previous_library": prior,
                "campaign_dir": path,
                "environment": {"SCION_PROBLEM_DATA_ROOT": str(cv.VRP_DIR)} if key == "cv" else {},
                "argv": args,
                "budget": h.BUDGET.copy(),
            }
        )
    plan = {"sequential_runs": rows}
    report = preview.preview(h, plan)
    return h, plan, report


def test_visibility_for_both_questions(study):
    h, plan, report = study
    assert report == preview.audit_visibility(h, plan)
    assert report["provider_calls"] == report["formal_stages"] == report["observations"] == 0
    assert len(report["rows"]) == 8
    for row in plan["sequential_runs"]:
        evidence = report["rows"][row["run_ref"]]
        assert bool(evidence["prior_entries"]) == row["imported"]
        assert sum(t["matches_current"] for t in evidence["inputs"]) == 1
        assert not Path(row["campaign_dir"]).exists()


def test_allocation_and_pairwise_failures(study):
    h, plan, _ = study
    rows = [r for r in plan["sequential_runs"] if r["pair"] == "cv"]
    with pytest.raises(ValueError, match="incomplete allocation"):
        preview.audit_visibility(h, {"sequential_runs": rows[:-1]})
    with pytest.raises(ValueError, match="duplicate allocation"):
        preview.audit_visibility(h, {"sequential_runs": [rows[0], rows[0]]})
    views = {r["arm"]: preview.inspect(r, h=h)[0] for r in rows}
    for arm, value in views.items():
        changed = json.loads(value)
        changed["system"].append({"text": "extra hint"})
        with pytest.raises(ValueError, match="unassigned"):
            preview._pairwise({**views, arm: preview.encode(changed)})
    # Even a plausible change to metadata of an imported row is a C/D difference.
    d = json.loads(views["D"])
    entry = next(
        e
        for e in d["context"]["research_material_index"]
        if "import-" in e.get("origin_scope", "")
    )
    entry["branch"] = "another-branch"
    with pytest.raises(ValueError, match="C/D"):
        preview._pairwise({**views, "D": preview.encode(d)})


@pytest.fixture
def first_trace(study, tmp_path):
    h, plan, _ = study
    row = plan["sequential_runs"][0]
    assert row["arm"] == "D"
    folder = h.PRIVATE / "exercise" / row["run_ref"]
    first = h.read(folder / "first.json")
    shutil.copytree(folder / "campaign/public_research", tmp_path / "public_research")
    current = dict(row, campaign_dir=str(tmp_path), argv=row["argv"].copy())
    current["argv"][current["argv"].index("--campaign-dir") + 1] = str(tmp_path)
    trace = {
        "request_kind": preview.H,
        "tool_name": preview.H,
        "tool_schema": first["tool"]["input_schema"],
        "user_prompt": first["prompt"],
        "structured_context": first["context"],
        "system_blocks": first["system"],
    }
    return h, current, trace, tmp_path / "public_research"


def test_actual_request_and_unassigned_changes(first_trace):
    h, row, trace, _ = first_trace
    preview.inspect(row, actual=trace, h=h)
    for change in (
        {"user_prompt": trace["user_prompt"].replace("research_material_navigation", "changed")},
        {"user_prompt": "extra hint " + trace["user_prompt"]},
        {"system_blocks": trace["system_blocks"] + [{"text": "extra hint"}]},
        {"tool_schema": {"oneOf": trace["tool_schema"]["oneOf"][:-1]}},
    ):
        with pytest.raises(ValueError):
            preview.inspect(row, actual=dict(trace, **change), h=h)
    with pytest.raises(ValueError, match="unassigned question"):
        preview.inspect(dict(row, question="extra hint"), h=h)
    with pytest.raises(ValueError, match="budget"):
        preview._config(dict(row, budget=dict(row["budget"], physical_calls=145)))
    with pytest.raises(ValueError, match="wrong treatment"):
        preview._config(dict(row, arm="C"))


def test_current_input_and_imported_bytes_must_match(first_trace):
    h, row, trace, public = first_trace
    entries = trace["structured_context"]["research_material_index"]
    old = next(
        e
        for e in entries
        if e.get("origin_scope", "").startswith("import-") and e["kind"] == "note"
    )
    (public / old["ref"]).write_bytes(b"x" * old["bytes"])
    with pytest.raises(ValueError, match="altered material"):
        preview.inspect(row, actual=trace, h=h)
    current = public / h.LOCAL
    changed = current.read_bytes().replace(b'"capacity": 20', b'"capacity": 21')
    assert changed != current.read_bytes()
    current.write_bytes(changed)
    with pytest.raises(ValueError, match="wrong input"):
        preview.inspect(row, actual=trace, h=h)


@pytest.mark.parametrize("arm", list("ABCD"))
def test_code_permissions_and_terminal_options(study, tmp_path, arm):
    h, plan, _ = study
    row = next(r for r in plan["sequential_runs"] if r["arm"] == arm and r["pair"] == "cv")
    settings = preview._config(row)
    flags = asdict(settings)
    for k in ("public_observation_enabled", "research_materials_enabled", "budget"):
        flags.pop(k)
    ctrl = make_controller(
        tmp_path,
        limits=settings.budget,
        imports=[h.library("cv")] if row["imported"] else [],
        **flags,
    )
    session = opened(ctrl)
    selected = note(session)
    handoff = session.freeze_handoff(hypothesis(), [selected["ref"]])
    code = opened(ctrl, "code", handoff=handoff)
    code.research_context = lambda: dict(
        context(limit=1),
        current_question=row["question"],
        provider_calls={"cap": 144, "budget_admitted": 3, "remaining": 141},
    )
    for kind, tool in (
        (preview.C, bind_code_research_turn_tool(CodeResearchLimits())),
        (preview.FINAL, CODE_RESEARCH_FINALIZE_TOOL),
    ):
        rendered = code.augment(
            replace(ctests._snapshot(), provider_tool=tool), actions=kind == preview.C
        )
        text = rendered.user_prompt
        schema = rendered.provider_tool["input_schema"]
        ctx = rendered.structured_context
        preview.options(row, kind, text, schema, ctx)
        extra = deepcopy(schema)
        extra["oneOf"].append(preview.research_set.read_schema(settings.budget))
        with pytest.raises(ValueError):
            preview.options(row, kind, text, extra, ctx)
        with pytest.raises(ValueError):
            preview.options(
                row, kind, text.replace(HEADER, preview.GUIDANCE + HEADER), schema, ctx
            )
        if row["imported"]:
            prior = next(
                e for e in session.entries if e.get("origin_scope", "").startswith("import-")
            )
            assert (
                code.execute(
                    {"action": "read_research", "ref": prior["ref"], "offset": 0, "length": 1}
                )["reason_code"]
                == "REF_NOT_VISIBLE"
            )
            ctx["research_material_index"].append(prior)
            with pytest.raises(ValueError, match="history|H material"):
                preview.options(row, kind, text, schema, ctx)
    code.close()
