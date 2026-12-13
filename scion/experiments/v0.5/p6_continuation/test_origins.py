"""Synthetic controls for the transfer audit. No need for the experiment volume."""

import json

import pytest
from origins import Catalog, corroborates, delivered, verify_originals, verify_run

INPUT = "materials/000001.input"
OBS = "observation-000001/public.json"
REQUEST = "observation-000001/public_request.json"
SOLVE = "observation-000001/subject.result"
CHECK = "observation-000001/checker.result"
IMPORT = "import-000001"
SESSION = "session-000001"
SCOPE = f"{IMPORT}/{SESSION}"


def dump(obj):
    return json.dumps(obj).encode()


@pytest.fixture
def corpus():
    condition = {"role": "current", "source_ref": SESSION + "/current"}
    data = {
        OBS: {
            "ref": OBS,
            "mode": "subject_run",
            "execution": "completed",
            "capture": "complete",
            "data": "valid",
            "request_ref": REQUEST,
            "output_refs": [SOLVE, CHECK],
            "source_condition": condition,
        },
        REQUEST: {
            "mode": "subject_run",
            "source_role": "current",
            "input_ref": INPUT,
            "seed": 17,
            "public_args": {},
        },
        INPUT: {"qty": 32},
        SOLVE: {"outcome": "returned", "solution": {"routes": [[1]]}},
        CHECK: {"feasibility": "pass", "consistency": "pass", "value": 1800},
    }
    rows = {}
    files = {}
    for i, (name, kind) in enumerate(
        [
            (OBS, "observation"),
            (REQUEST, "request"),
            (INPUT, "input"),
            (SOLVE, "output"),
            (CHECK, "output"),
        ]
    ):
        ref = f"continuity/files/set-000001/{i}.bin"
        files[ref] = dump(data[name])
        rows[name] = {
            "ref": ref,
            "bytes": len(files[ref]),
            "phase": "hypothesis",
            "kind": kind,
            "source_condition": None
            if name == INPUT
            else {"role": "current", "source_ref": IMPORT + "/" + condition["source_ref"]},
            "origin_scope": SCOPE,
            "origin_ref": name,
            "reference_origins": [{"scope": SCOPE, "ref": name}, {"scope": IMPORT, "ref": str(i)}],
        }
    rows[OBS]["dependencies"] = [v["ref"] for name, v in rows.items() if name != OBS]
    files[INPUT] = dump({"qty": 33})
    rows["local"] = {
        "ref": INPUT,
        "kind": "input",
        "bytes": len(files[INPUT]),
        "phase": "public",
        "source_condition": None,
    }
    return rows, files


def resolve(corpus):
    rows, files = corpus
    return Catalog(rows.values(), files.__getitem__).resolve(rows[OBS]["ref"])


def change(corpus, key, **fields):
    rows, files = corpus
    ref = rows[key]["ref"]
    files[ref] = dump({**json.loads(files[ref]), **fields})
    rows[key]["bytes"] = len(files[ref])


def test_same_name_and_length(corpus):
    refs, data = resolve(corpus)
    assert refs["input"] != INPUT and data["input"] == {"qty": 32}
    assert len(corpus[1][INPUT]) == len(corpus[1][refs["input"]])


def test_duplicate_in_same_scope(corpus):
    rows, _ = corpus
    rows["duplicate"] = {**rows[INPUT], "ref": "another.bin"}
    with pytest.raises(ValueError, match="ambiguous"):
        resolve(corpus)


@pytest.mark.parametrize(
    "problem",
    ["missing", "swapped", "unavailable", "declared", "wrong_kind", "condition", "version"],
)
def test_never_default_to_local_input(corpus, problem):
    rows, _ = corpus
    if problem == "missing":
        del rows[INPUT]
    elif problem == "swapped":
        rows[OBS]["dependencies"].remove(rows[INPUT]["ref"])
        rows[OBS]["dependencies"].append(INPUT)
    elif problem == "declared":
        rows[OBS]["missing_dependencies"] = ["missing"]
    elif problem == "unavailable":
        rows[INPUT]["availability"] = "unavailable"
    elif problem == "wrong_kind":
        rows[INPUT]["kind"] = "note"
    elif problem == "condition":
        rows[CHECK]["source_condition"]["source_ref"] = "session-000002/current"
    elif problem == "version":
        rows[CHECK]["origin_scope"] = "import-000002/session-000001"
    with pytest.raises(ValueError):
        resolve(corpus)


@pytest.mark.parametrize(
    "field,value", [("capture", "partial"), ("execution", "error"), ("data", "not_checked")]
)
def test_no_pass_for_incomplete_observation(corpus, field, value):
    change(corpus, OBS, **{field: value})
    with pytest.raises(ValueError, match="incomplete"):
        resolve(corpus)


def test_foreign_checker(corpus):
    change(corpus, OBS, output_refs=[SOLVE, "observation-000002/checker.result"])
    with pytest.raises(ValueError, match="missing output"):
        resolve(corpus)


def test_no_pass_with_failed_checker(corpus):
    change(corpus, CHECK, feasibility="fail")
    with pytest.raises(ValueError, match="unsuccessful"):
        resolve(corpus)


def test_equal_length_replacement_detected_by_originals(corpus, tmp_path):
    rows, files = corpus
    item = rows[INPUT]
    item.update(availability="available", session=1, branch="branch", dependencies=[])
    corpus_root = tmp_path / "continuity"
    corpus_root.mkdir()
    ref = item["reference_origins"][-1]["ref"]
    (tmp_path / "materials").mkdir()
    (tmp_path / INPUT).write_bytes(files[item["ref"]])
    (corpus_root / ref).write_bytes(files[item["ref"]])
    original = {**item, "ref": ref, "origin_scope": SESSION}
    (corpus_root / "index.json").write_bytes(dump({"entries": [original]}))
    catalog = Catalog([item], files.__getitem__)
    assert verify_originals(catalog, tmp_path) == 1
    files[item["ref"]] = files[INPUT]
    with pytest.raises(ValueError, match="changed projection bytes"):
        verify_originals(catalog, tmp_path)


def test_checker_applies_only_to_its_recorded_instance_and_solution(corpus, tmp_path):
    _, data = resolve(corpus)
    folder = tmp_path / "observation-000001"
    (folder / "input").mkdir(parents=True)
    (folder / "checker_input").mkdir()
    for key, path in [
        ("checker", CHECK),
        ("subject", SOLVE),
        ("observation", OBS),
        ("request", REQUEST),
    ]:
        (tmp_path / path).write_bytes(dump(data[key]))
    usage = {k: {"started": True, "returncode": 0} for k in ("subject", "checker")}
    (folder / "record.json").write_bytes(dump({**data["observation"], "usage": usage}))
    (folder / "input/instance.json").write_bytes(dump(data["input"]))
    (folder / "input/request.json").write_bytes(
        dump({**data["request"], "instance": data["input"]})
    )
    (folder / "checker_input/request.json").write_bytes(
        dump({"instance": data["input"], "solution": data["subject"]["solution"]})
    )
    verify_run(tmp_path, data)
    with pytest.raises(ValueError, match="different input"):
        verify_run(tmp_path, {**data, "input": {"qty": 33}})
    with pytest.raises(ValueError, match="different checker"):
        verify_run(tmp_path, {**data, "checker": {**data["checker"], "value": 3000}})
    (folder / "checker_input/request.json").write_bytes(
        dump({"instance": data["input"], "solution": {}})
    )
    with pytest.raises(ValueError, match="different solution"):
        verify_run(tmp_path, data)


def test_suffix_and_duplicates_do_not_complete_a_read():
    spans = [("T001", 5, 10), ("T002", 0, 4), ("T003", 5, 10)]
    assert delivered(spans, 10) is None
    assert delivered([*spans, ("T004", 4, 6)], 10) == "T004"
    assert delivered([], 0) is None


def test_argument_presence_is_not_analysis_use(corpus):
    refs, old = resolve(corpus)
    out = json.dumps(
        {"prior": {"routes": old["subject"]["solution"]["routes"], "checker": old["checker"]}}
    )
    script = f"old=load('{refs['subject']}')\nb=solve(x,old,load('{refs['checker']}'))"
    assert not corroborates("cv2", "pass", out, refs, old)
    assert not corroborates("cv2", script, "{}", refs, old)
    assert corroborates("cv2", script, out, refs, old)
