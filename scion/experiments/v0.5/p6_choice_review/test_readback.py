"""Only synthetic public files. Do not touch the frozen campaigns."""

from copy import deepcopy

import pytest
from packets import blind, clean
from readback import explicit_page, key_error, literal_refs, read_complete
from scion.observation.materials import ResearchMaterials
from scion.observation.source import ObservationError


def materials(root, limit=65536):
    return ResearchMaterials(
        root,
        max_storage_bytes=100000,
        max_read_bytes=limit,
        max_search_matches=5,
        max_search_scan_bytes=10000,
    )


def write_pair(store, text="print('study')"):
    name = store.append("script", text.encode())
    row = {
        "ref": name,
        "kind": "script",
        "phase": "hypothesis",
        "bytes": len(text.encode()),
        "source_condition": {"role": "current", "source_ref": "retained-000001"},
    }
    first = {
        "id": "T001",
        "session": "H1",
        "success": True,
        "response": {"action": "write_research", "kind": "script", "content": text},
    }
    second = {
        "id": "T002",
        "session": "H1",
        "success": True,
        "arrived": [{"action": "write_research", "ok": True, **deepcopy(row)}],
    }
    return first, second, {name: row}, "script"


def check_pair(store):
    name = "observation-000004/checker.result"
    path = store.root / name
    path.parent.mkdir()
    path.write_bytes(b"abc")
    condition = {
        "role": "draft",
        "draft_revision": 3,
        "source_ref": "session-000002/draft",
    }
    row = {
        "ref": name,
        "kind": "output",
        "phase": "code",
        "bytes": 3,
        "source_condition": condition,
    }
    first = {
        "id": "T005",
        "session": "C2",
        "success": True,
        "revision": 3,
        "response": {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "draft",
        },
    }
    second = {
        "id": "T006",
        "session": "C2",
        "success": True,
        "revision": 3,
        "arrived": [
            {
                "action": "observe",
                "ok": True,
                "mode": "subject_run",
                "execution": "completed",
                "capture": "complete",
                "data": "valid",
                "source_condition": deepcopy(condition),
                "ref": "observation-000004/public.json",
                "output_refs": [name],
            }
        ],
    }
    return first, second, {name: row}, "output"


@pytest.mark.parametrize(
    "limit,size,full", [(8, 8, False), (9999, 4096, False), (100, 12, True)]
)
def test_serialized_size_and_page(tmp_path, limit, size, full):
    store = materials(tmp_path, limit)
    pair = write_pair(store, "列" * (4 if full else 2100))
    page = explicit_page(store, *pair)
    assert (
        page["bytes"] == size
        and page["encoded_bytes"] > size
        and page["complete"] == full
    )


@pytest.mark.parametrize(
    "change",
    [
        "absent",
        "later",
        "next_C",
        "other_phase",
        "wrong_version",
        "wrong_role",
        "incomplete",
        "off_index",
        "imported",
        "unavailable",
        "unlinked",
        "foreign",
        "duplicate",
        "failed_request",
        "different_source",
        "wrong_kind",
    ],
)
def test_no_implicit_access(tmp_path, change):
    store = materials(tmp_path)
    first, second, index, kind = check_pair(store)
    result = second["arrived"][0]
    entry = next(iter(index.values()))
    if change == "absent":
        second = None
    elif change == "later":
        second["id"] = "T008"
    elif change == "next_C":
        second["session"] = "C3"
    elif change == "other_phase":
        entry["phase"] = "hypothesis"
    elif change == "wrong_version":
        first["revision"] = 2
    elif change == "wrong_role":
        first["response"]["source_role"] = "current"
    elif change == "incomplete":
        result["capture"] = "partial"
    elif change == "off_index":
        index = {}
    elif change == "imported":
        entry["origin_scope"] = "import-123"
    elif change == "unavailable":
        entry["availability"] = "unavailable"
    elif change == "unlinked":
        result["output_refs"] = []
    elif change == "foreign":
        result["ref"] = "observation-000005/public.json"
    elif change == "duplicate":
        second["arrived"].append(result)
    elif change == "failed_request":
        first["success"] = False
    elif change == "different_source":
        entry["source_condition"]["source_ref"] = "other"
    elif change == "wrong_kind":
        entry["kind"] = "script"
    assert explicit_page(store, first, second, index, kind) is None


def test_failure_is_not_receipt(tmp_path):
    store = materials(tmp_path)
    pair = check_pair(store)
    pair[1]["success"] = False
    assert not explicit_page(store, *pair)["successful_turn"]
    assert not read_complete([pair[1]], next(iter(pair[2])))


def test_no_reconstruction_on_missing_file(tmp_path):
    store = materials(tmp_path)
    pair = write_pair(store)
    (tmp_path / next(iter(pair[2]))).unlink()
    with pytest.raises(ObservationError):
        explicit_page(store, *pair)


def test_own_read_requires_success_and_full_contiguous_range():
    def event(start, end, ok=True):
        return {
            "success": ok,
            "arrived": [
                {
                    "action": "read_research",
                    "ref": "r",
                    "ok": True,
                    "offset": start,
                    "next_offset": end,
                    "total_bytes": 10,
                }
            ],
        }

    assert not read_complete([event(2, 10)], "r")
    assert not read_complete([event(0, 4), event(5, 10)], "r")
    assert not read_complete([event(0, 4), event(4, 10, False)], "r")
    assert read_complete([event(3, 10), event(0, 4)], "r")


def test_observed_error_distinct_from_literal():
    assert key_error("KeyError: 'key'") is None
    assert key_error("KeyError: 'materials/000001.input'\n") == "materials/000001.input"
    assert key_error("KeyError: 'materials/000001.input'\nStopIteration") is None
    assert literal_refs("if False: pass\n'" + "materials/000001.input" + "'") == {
        "materials/000001.input"
    }


def test_initial_blinding():
    timeline = {
        "id": "101",
        "question": "q",
        "terminal": "private",
        "events": [
            {
                "id": "T001",
                "session": "H1",
                "turn": 0,
                "success": True,
                "response": {"action": "ready"},
                "revision": 99,
                "arrived": [],
                "other_results": [],
            }
        ],
    }
    initial = blind(timeline, {"instance": {}})
    assert "revision" not in initial["events"][0] and "terminal" not in initial
    with pytest.raises(ValueError):
        clean({"body": "code_evidence_guidance"})


def test_last_incumbent_tracks_successive_bests_and_excludes_tail():
    from tails import incumbent

    record = {
        "solver_algorithm_active": True,
        "solver_algorithm_solution_valid": True,
        "solver_algorithm_solution_progress": {
            "initial_total_distance": 2132,
            "final_total_distance": 2124,
        },
        "solver_algorithm_total_distance": 2124,
        "solver_algorithm_search_iterations": 2,
        "solver_algorithm_alns_iteration_trace": [
            {
                "iteration": i,
                "accepted": True,
                "acceptance_reason": "new_best",
                "best_improved": True,
                "candidate_after_polish_distance": v,
            }
            for i, v in enumerate([2129, 2125], 1)
        ],
    }
    assert incumbent(record)["tail_reduction"] == 1
    record["solver_algorithm_alns_iteration_trace"].pop(0)
    with pytest.raises(ValueError, match="incomplete"):
        incumbent(record)
    record["solver_algorithm_search_iterations"] = 1
    with pytest.raises(ValueError, match="iteration"):
        incumbent(record)
