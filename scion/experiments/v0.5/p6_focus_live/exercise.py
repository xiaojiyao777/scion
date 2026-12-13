"""Compare the actual first H request of each allocation, with no generation or observation."""

import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from scion.cli.main import app
from scion.observation.material_prompt import HEADER
from scion.proposal.engine import CreativeLayer
from tools.p6_material_reuse import encode, file_bytes, require
from typer.testing import CliRunner

sys.path.append(str(Path(__file__).resolve().parents[1] / "p6_focus"))
import focus

ROLES = {"a": {"implicit", "named"}, "b": {"empty", "with"}}


def control(snapshot, text, study):
    """Match both renderings before removing the one assigned treatment."""
    if study == "a":
        return focus.normalized(snapshot, text)
    require(study == "b", "unknown study")
    first = deepcopy(snapshot)
    ctx = first["context"]
    focus.verify_question(ctx, first["prompt"], first["system"], text, True)
    pub = ctx["public_observation"]
    require(not pub["tool_results"], "expected initial request")
    for name in ("wall_seconds", "cpu_seconds", "stored_bytes"):
        pub["usage"].pop(name)
    pub["research_run"].pop("outer_wall_remaining_sec")
    # Only the inserted prior changes the local set number. Keep all other references.
    local = []
    for entry in ctx["research_material_index"]:
        if entry.get("origin_scope", "").startswith("import-"):
            continue
        if entry["kind"] == "source":
            entry["ref"] = entry["ref"].replace(
                "continuity/files/set-000002/", "continuity/files/set-000001/"
            )
        local.append(entry)
    ctx["research_material_index"] = local
    # verify_question has already checked the original rendering byte for byte.
    prefix, _, _ = first["prompt"].rpartition(HEADER)
    first["prompt"] = prefix
    return encode(first)


def verify_import(public, entries, source):
    """Inspect the imported rows and files under their new public addresses."""
    imported = [e for e in entries if e.get("origin_scope", "").startswith("import-")]
    if source is None:
        require(not imported, "unexpected library")
        return 0
    old = focus.read(source / "index.json")["entries"]
    require(old and len(old) == len(imported), "incomplete library")
    mapping = {r["ref"]: f"continuity/files/set-000001/{i:06}.bin" for i, r in enumerate(old)}
    for row, orig in zip(imported, old, strict=True):
        require(
            row["ref"] == mapping[orig["ref"]]
            and row["origin_ref"] == orig["origin_ref"]
            and row["origin_scope"] == "import-000001/" + orig["origin_scope"]
            and row["reference_origins"][-1] == {"scope": "import-000001", "ref": orig["ref"]}
            and row["availability"] == "available"
            and row["source_availability"] == "projection_only"
            and not row["missing_dependencies"]
            and row["dependencies"] == [mapping[d] for d in orig["dependencies"]]
            and row.get("supersedes_ref") == mapping.get(orig.get("supersedes_ref"))
            and row["kind"] == orig["kind"]
            and row["bytes"] == orig["bytes"]
            and file_bytes(public, row["ref"]) == file_bytes(source, orig["ref"]),
            "altered material or dependency",
        )
    return len(old)


def verify_local(public, entries, tree, imported):
    root = public / "retained_sources/retained-000001"
    require(focus.files(root / "tree") == tree, "incomplete local tree")
    paths = focus.read(root / "source.json")["public_paths"]
    rows = [e for e in entries if e.get("origin_scope") == "retained-000001"]
    require(
        len(entries) == 1 + len(rows) + imported
        and paths
        and paths == [r["source_path"] for r in rows],
        "local source inventory",
    )
    number = 2 if imported else 1
    for i, row in enumerate(rows):
        raw = file_bytes(public, row["ref"])
        require(
            row["kind"] == "source"
            and row["ref"] == f"continuity/files/set-{number:06}/{i:06}.bin"
            and row["source_availability"] == "retained"
            and row["bytes"] == len(raw)
            and raw == tree[Path(row["source_path"])],
            "local source changed",
        )
    return len(paths)


def argv_for(row, campaign):
    args = row["argv"][4:].copy()
    index = args.index("--campaign-dir") + 1
    require(
        args[index] == row["campaign_dir"]
        and str(campaign) != args[index]
        and args.count("--campaign-dir") == 1
        and "--mock-llm" not in args,
        "invalid campaign path",
    )
    args[index] = str(campaign)
    return args + ["--mock-llm"]


def run(row, folder):
    campaign = folder / "campaign"
    args = argv_for(row, campaign)
    focus.require(not campaign.exists(), "repeated exercise")
    from live import save

    save(folder / "argv.json", args)
    calls = []

    def step(_, snapshot):
        calls.append(1)
        require(len(calls) == 1, "unexpected H request")
        save(
            folder / "first.json",
            {
                "context": snapshot.structured_context,
                "prompt": snapshot.user_prompt,
                "system": snapshot.system_blocks,
                "tool": snapshot.provider_tool,
            },
        )
        return {"action": "conclude_research", "reason": "仅核对首轮公开输入。"}

    with (
        patch.dict(os.environ, row["environment"]),
        patch.object(CreativeLayer, "call_hypothesis_research_turn", step),
        patch(
            "scion.proposal.engine.provider_call.ProviderCaller.call",
            side_effect=AssertionError("generation"),
        ) as provider,
    ):
        out = CliRunner().invoke(app, args)
        provider.assert_not_called()
    (folder / "cli.log").write_text(out.output)
    require(out.exit_code == 0 and len(calls) == 1, (out.output[-700:], repr(out.exception)))


def inspect(row, folder, case):
    from live import STUDY, files, fixture, library, original, read

    pair, role, text = row["pair"], row["role"], row["question"]
    require(role in ROLES[STUDY] and row["imported"] == (role != "empty"), "wrong arm")
    expected = case["question"] + ("\n" + focus.REFERENCE if role == "named" else "")
    require(
        text == expected and text.endswith(focus.REFERENCE) == (role != "implicit"),
        "wrong question",
    )
    campaign = folder / "campaign"
    public = campaign / "public_research"
    require(read(folder / "argv.json") == argv_for(row, campaign), "changed arguments")
    first = read(folder / "first.json")
    ctx = first["context"]
    info = ctx["public_observation"]
    require(
        ctx["hypothesis_research"]["turn_index"] == 0
        and info["materials_enabled"]
        and info["observation_enabled"]
        and "evidence_refs" in json.dumps(first["tool"]),
        "missing capabilities",
    )
    entries = focus.verify_question(ctx, first["prompt"], first["system"], text, True)
    inputs = focus.targets(entries, public, case["instance"])
    if STUDY == "a":
        focus.contrasts(inputs, pair)
    elif row["imported"]:
        (old,) = [e for e in inputs if e["origin"] == focus.LOCAL]
        require(old["matches_current"], "different predecessor input")
    prior = None
    if row["imported"]:
        prior = library(pair)
        require(files(prior) == files(original(pair)), "library drift")
    imported = verify_import(public, entries, prior)
    tree = files(fixture(pair) / "tree")
    local = verify_local(public, entries, tree, imported)
    status = read(campaign / "status.json")
    require(
        read(campaign / "research_input.json") == {"current_question": text, "observations": []}
        and status["run_result"]["stop_reason"] == "research_concluded"
        and status["run_result"]["evaluated_rounds"]
        == status["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
        and not list((campaign / "llm_traces").glob("*.json"))
        and not list(public.glob("observation-*"))
        and (public / "continuity/index.json").is_file()
        and not (public / "material_failure.json").exists()
        and files(campaign / "champions/champion_v1") == tree,
        "incorrect offline terminal",
    )
    return control(first, text, STUDY), {
        "pair": pair,
        "role": role,
        "imported": imported,
        "sources": local,
        "inputs": inputs,
    }


def verify():
    from live import PRIVATE, STUDY, cases, plan

    fixture_cases = cases()
    pairs = {name: {} for name in fixture_cases}
    report = {}
    for row in plan()["sequential_runs"]:
        pair, role, name = row["pair"], row["role"], row["run_ref"]
        require(name not in report and role not in pairs[pair], "duplicate allocation")
        pairs[pair][role], report[name] = inspect(
            row, PRIVATE / "exercise" / name, fixture_cases[pair]
        )
    require(len(pairs) == {"a": 4, "b": 2}[STUDY], "wrong number of pairs")
    for key, snapshots in pairs.items():
        require(
            set(snapshots) == ROLES[STUDY] and len(set(snapshots.values())) == 1,
            f"mismatched first requests in {key}",
        )
    return {
        "rows": report,
        "render_match": True,
        "provider_calls": 0,
        "formal_stages": 0,
        "observations": 0,
    }


if __name__ == "__main__":
    from live import PRIVATE, SOURCE, plan, save

    os.umask(0o077)
    require(__debug__, "disabled assertions")
    require(Path(sys.modules["scion.cli.main"].__file__).is_relative_to(SOURCE), "wrong CLI source")
    os.chdir(SOURCE)
    home = PRIVATE / "exercise"
    home.mkdir()
    for item in plan()["sequential_runs"]:
        run(item, home / item["run_ref"])
    save(home / "passed.json", verify())
