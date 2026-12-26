"""All votes below are mechanical fixtures, never reviewer submissions."""

import json

import calibration as c
import pytest


def fixture():
    scenes = c.load(c.HERE / "scenes.json")
    form = {}
    for k, (votes, anchor) in c.load(c.HERE / "expected.json").items():
        citation = scenes[k][1][0][2]
        form[k] = [votes, anchor, [[1, citation]], "test fixture only"]
    return scenes, form


def fill(root, stage="first"):
    form = fixture()[1]
    for who in c.NAMES:
        c.save(root / who / (stage + ".json"), form)


def test_prepared_views_are_equivalent_and_anonymous(tmp_path):
    c.packet(tmp_path)
    scenes = c.validate_bundle(tmp_path, disclosed=False)
    for who in c.NAMES:
        path = tmp_path / who
        assert {p.name for p in path.iterdir()} == {"rules.md", "initial.json"}
        initial = c.load(path / "initial.json")
        assert list(initial) == list(scenes)
        assert all(initial[k] == scene[:2] for k, scene in scenes.items())
        assert (path / "initial.json").read_bytes() == (
            tmp_path / "north/initial.json"
        ).read_bytes()


def test_reveal_requires_both_complete(tmp_path):
    c.packet(tmp_path)
    _, form = fixture()
    c.save(tmp_path / "north/first.json", form)
    with pytest.raises(FileNotFoundError):
        c.reveal(tmp_path)
    del form["K09"]
    c.save(tmp_path / "south/first.json", form)
    with pytest.raises(ValueError, match="missing or extra"):
        c.reveal(tmp_path)
    assert not any((tmp_path / who / "details.json").exists() for who in c.NAMES)


def test_report_requires_both_finals_and_unchanged_first(tmp_path):
    c.packet(tmp_path)
    fill(tmp_path)
    c.reveal(tmp_path)
    with pytest.raises(FileNotFoundError):
        c.report(tmp_path, write=True)
    fill(tmp_path, "final")
    path = tmp_path / "north/first.json"
    with path.open("a") as out:
        out.write("\n")
    with pytest.raises(ValueError, match="first changed"):
        c.report(tmp_path, write=True)
    assert not (tmp_path / "control/final").exists()


def test_no_resubmission_and_exact_recomputation(tmp_path):
    c.packet(tmp_path)
    fill(tmp_path)
    c.reveal(tmp_path)
    fill(tmp_path, "final")
    report = c.report(tmp_path, write=True)
    assert report["physical_checks_match"] and report["semantic_review_required"]
    assert report["cases"] == 16 and report["votes_per_review"] == 80
    assert c.report(tmp_path, write=False) == report
    assert c.load(tmp_path / "control/comparison.json") == json.loads(
        json.dumps(report)
    )
    with pytest.raises(FileExistsError):
        c.report(tmp_path, write=True)
    with pytest.raises(ValueError):
        c.reveal(tmp_path)


def test_lost_receipt_and_impossible_union_are_distinguished():
    scenes, _ = fixture()
    first = {name: fixture()[1] for name in c.NAMES}
    final = {name: fixture()[1] for name in c.NAMES}
    final["north"]["K09"][0] = "NN---"
    final["south"]["K94"][0] = "YNYNY"
    final["south"]["K94"][1]["J"] = [2, 2, 5, 6, 6, 7]
    result = c.comparison(scenes, first, final, c.load(c.HERE / "expected.json"))
    assert not result["physical_checks_match"]
    assert result["final_vote_mismatch"] == {"north": ["K09.R"], "south": ["K94.J"]}
    assert result["final_witness_mismatch"]["south"] == ["K94.J"]
    assert set(result["different_votes"]["final"]) == {"K09.R", "K94.J"}
    assert result["changes"]["north"] == {"R ?->N": 1}


def test_same_vote_mismatched_actions_and_quotes_preserved():
    scenes, _ = fixture()
    first = {name: fixture()[1] for name in c.NAMES}
    final = {name: fixture()[1] for name in c.NAMES}
    final["north"]["K73"][1]["R"][-1] = 6
    final["south"]["K21"][2] = [[2, "fabricated quote"]]
    result = c.comparison(scenes, first, final, c.load(c.HERE / "expected.json"))
    assert not result["physical_checks_match"]
    assert not result["different_votes"]["final"]
    assert result["final_witness_mismatch"]["north"] == ["K73.R"]
    assert result["citations"]["final"]["south"]["unmatched"] == {"K21": [1]}


def test_expected_chains_preserve_order_and_subject():
    scenes, form = fixture()
    assert set(scenes) == set(form)
    for k, (_, anchors, _, _) in form.items():
        events = scenes[k][1]
        for item, chain in anchors.items():
            strict = {"R": "<<=<", "E": "<<=<<", "I": "=<", "T": "=<", "J": "=<<=<"}[
                item
            ]
            assert len(strict) + 1 == len(chain)
            for i, op in enumerate(strict):
                assert (
                    chain[i] < chain[i + 1] if op == "<" else chain[i] <= chain[i + 1]
                )
            sessions = [events[n - 1][0] for n in chain]
            if item == "T":
                assert sessions[0] == sessions[1] and sessions[-1].startswith("C")
            else:
                assert len(set(sessions)) == 1
            if item == "J":
                assert anchors["R"] == chain[1:]
                assert anchors["I"] == chain[:3]


def test_structural_errors_rejected(tmp_path):
    path = tmp_path / "input.json"
    path.write_text('{"K73": 0, "K73": 1}')
    with pytest.raises(ValueError, match="duplicate key"):
        c.load(path)
    scenes, form = fixture()
    form["K73"][1]["R"][0] = True
    with pytest.raises(ValueError, match="witness"):
        c.check_form(scenes, form)
    form["K73"][1] = {}
    with pytest.raises(ValueError, match="witness"):
        c.check_form(scenes, form)
