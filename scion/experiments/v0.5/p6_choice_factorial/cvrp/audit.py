"""Post-hoc offline readability check. Does not modify or rerun a session."""

import argparse
import json
from base64 import b64decode
from pathlib import Path

from scion.observation.materials import ResearchMaterials
from tools.p6_loop_evidence import binary, read, require, same, timeline

from . import calibrate, verify


def accessible(log, row, size):
    """An indexed page at the next turn is distinct from an actual delivery."""
    turn = log.at(row["receipt"])
    ref = turn.public_delta[0]["ref"].removesuffix("public.json") + "subject.result"
    require(
        ref in turn.public_delta[0]["output_refs"]
        and turn.index[ref]["kind"] == "output"
        and log.receipt(turn, ref) is None,
        "unexpected availability or delivery",
    )
    limits = (
        "max_storage_bytes",
        "max_read_bytes",
        "max_search_matches",
        "max_search_scan_bytes",
    )
    require(log.public.is_dir(), "missing public folder")
    bank = ResearchMaterials(log.public, **{k: turn.limits[k] for k in limits})
    page = bank.read(ref, visible=tuple(turn.index), offset=0, length=size)
    raw = b64decode(page["data"], validate=True)
    require(
        page["complete"]
        and page["offset"] == 0
        and page["next_offset"] == page["total_bytes"] == turn.index[ref]["bytes"]
        and raw == binary(log.public, ref),
        "incomplete public diagnostic",
    )
    return json.loads(raw)["diagnostics"], len(raw)


def phases(diag, row):
    """Inspect the diagnostics of this particular baseline and check final values."""
    probes = diag["solver_algorithm_objective_probes"]
    require(
        [p["name"] for p in probes[:3]]
        == ["initial_before_local_search", "vns_initial_before", "vns_initial_after"],
        "missing initial probes",
    )
    initial = probes[0]["total_distance"]
    require(
        all(
            p["total_distance"] == initial and p["objective"]["fleet_violation"] == 0
            for p in probes[:3]
        ),
        "initial search changed cost",
    )
    final = diag["solver_algorithm_total_distance"]
    require(
        same(diag["solver_algorithm_objective"], row["objective"])
        and row["objective"]["total_distance"] == final,
        "wrong final objective",
    )
    changes = diag["solver_algorithm_best_update_trace"]
    if not changes:
        require(initial == final, "unexplained improvement")
        return {"initial": initial, "final": final, "improvement_round": None}
    (improvement,) = changes
    step = improvement["iteration"]
    iteration = diag["solver_algorithm_alns_iteration_trace"][step - 1]
    require(
        iteration["iteration"] == step
        and iteration["best_improved"]
        and improvement["delta_from_previous_best"] == initial - final > 0
        and improvement["total_distance"]
        == iteration["candidate_after_polish_distance"]
        == final
        and iteration["candidate_after_repair_distance"] > final,
        "inconsistent improvement",
    )
    return {
        "initial": initial,
        "final": final,
        "improvement_round": step,
        "repair": iteration["candidate_after_repair_distance"],
        "operator_pair": improvement["operator_pair"],
    }


def audit(root):
    results = {}
    for folder, module, size in (
        ("order-01", calibrate, 65536),
        ("order-02", verify, 16384),
    ):
        directory = root / folder
        original = module.assess(directory, False)
        require(
            original["separates_predictions"] is False, "unexpected calibration outcome"
        )
        sessions = read(directory, "result.json")["sessions"]
        observations = []
        for key, rows in sessions.items():
            log = timeline(directory / key / "campaign")
            for row in rows:
                diag, length = accessible(log, row, size)
                observations.append(
                    dict(
                        session=key,
                        code=row["code"],
                        action=row["action"],
                        bytes=length,
                        **phases(diag, row),
                    )
                )
        require(len(observations) == 8, "missing measurement")
        results[folder] = {
            "original": original,
            "subject_pages_received": 0,
            "subject_pages_accessible": len(observations),
            "observations": observations,
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.root.absolute()), ensure_ascii=False, indent=2))
