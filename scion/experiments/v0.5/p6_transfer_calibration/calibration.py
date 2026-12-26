"""Isolated L14 semantic calibration. Synthetic events, no solver or model."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def unique(entries):
    obj = dict(entries)
    if len(obj) != len(entries):
        raise ValueError("duplicate key")
    return obj


def load(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def save(path, value):
    with path.open("x", encoding="utf8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.write("\n")


def packet(root):
    scenes = load(HERE / "scenes.json")
    if len(scenes) != 16 or scenes.keys() != load(HERE / "expected.json").keys():
        raise ValueError("allocation")
    control = root / "control"
    control.mkdir(parents=True, exist_ok=True)
    for name in ("design.md", "expected.json", "scenes.json", "rules.md"):
        original = (HERE / name).read_bytes()
        frozen = control / name
        if not frozen.exists():
            with frozen.open("xb") as f:
                f.write(original)
        if frozen.read_bytes() != original:
            raise ValueError("frozen input changed")
    for who in ("north", "south"):
        target = root / who
        target.mkdir()
        (target / "rules.md").write_bytes((control / "rules.md").read_bytes())
        save(target / "initial.json", {k: v[:2] for k, v in scenes.items()})
    save(control / "details.json", {k: v[2] for k, v in scenes.items()})


ITEMS = "REITJ"
NAMES = ("north", "south")
ANCHOR_LENGTH = {"R": 5, "E": 6, "I": 3, "T": 3, "J": 6}


def validate_bundle(root, *, disclosed):
    control = root / "control"
    for name in ("design.md", "expected.json", "rules.md", "scenes.json"):
        if (control / name).read_bytes() != (HERE / name).read_bytes():
            raise ValueError("frozen file changed")
    scenes = load(control / "scenes.json")
    if load(control / "details.json") != {k: v[2] for k, v in scenes.items()}:
        raise ValueError("supplement changed")
    for who in NAMES:
        path = root / who
        if (path / "rules.md").read_bytes() != (control / "rules.md").read_bytes():
            raise ValueError("review rules differ")
        if load(path / "initial.json") != {k: v[:2] for k, v in scenes.items()}:
            raise ValueError("first view differs")
        if disclosed:
            if (path / "details.json").read_bytes() != (
                control / "details.json"
            ).read_bytes():
                raise ValueError("second view differs")
        elif (path / "details.json").exists():
            raise ValueError("unexpected supplement")
    return scenes


def check_form(scenes, form):
    """Validate structure. Preserve dissent and misquotations for the comparison."""
    if not isinstance(form, dict) or form.keys() != scenes.keys():
        raise ValueError("missing or extra case")
    invalid = {}
    quotes = 0
    for k, row in form.items():
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError(f"{k} row shape")
        votes, anchors, citations, reason = row
        if (
            not isinstance(votes, str)
            or len(votes) != len(ITEMS)
            or set(votes) - set("YN?-")
        ):
            raise ValueError(f"{k} invalid votes")
        yes = {t for t, v in zip(ITEMS, votes, strict=True) if v == "Y"}
        if not isinstance(anchors, dict) or set(anchors) != yes:
            raise ValueError(f"{k} missing or extra witness")
        events = scenes[k][1]
        for t, chain in anchors.items():
            if (
                not isinstance(chain, list)
                or len(chain) != ANCHOR_LENGTH[t]
                or any(type(n) is not int or not 1 <= n <= len(events) for n in chain)
            ):
                raise ValueError(f"{k} malformed {t} witness")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{k} missing reason")
        if not isinstance(citations, list) or not citations:
            raise ValueError(f"{k} missing citations")
        for i, citation in enumerate(citations, 1):
            if not isinstance(citation, list) or len(citation) != 2:
                raise ValueError(f"{k} citation shape")
            n, text = citation
            if type(n) is not int or not isinstance(text, str):
                raise ValueError(f"{k} citation type")
            quotes += 1
            if (
                not 1 <= n <= len(events)
                or len(text.strip()) < 2
                or not any(text in field for field in events[n - 1][1:])
            ):
                invalid.setdefault(k, []).append(i)
    return {"quotes": quotes, "unmatched": invalid}


def collect(root, stage, scenes, *, write):
    from datetime import datetime, timezone

    target = root / "control" / stage
    originals = {who: (root / who / (stage + ".json")).read_bytes() for who in NAMES}
    forms = {
        who: json.loads(raw.decode("utf8"), object_pairs_hook=unique)
        for who, raw in originals.items()
    }
    for form in forms.values():
        check_form(scenes, form)
    if write:
        target.mkdir()
        for who in NAMES:
            (target / (who + ".json")).write_bytes(originals[who])
        (target / "sealed-utc").write_text(datetime.now(timezone.utc).isoformat())
    if not (target / "sealed-utc").is_file():
        raise ValueError(f"{stage} not sealed")
    for who in NAMES:
        if originals[who] != (target / (who + ".json")).read_bytes():
            raise ValueError(f"{stage} changed")
    return forms


def reveal(root):
    scenes = validate_bundle(root, disclosed=False)
    collect(root, "first", scenes, write=True)
    supplement = (root / "control/details.json").read_bytes()
    for who in NAMES:
        with (root / who / "details.json").open("xb") as output:
            output.write(supplement)


def comparison(scenes, first, final, expected):
    from collections import Counter

    if expected.keys() != scenes.keys():
        raise ValueError("different key")
    references = {
        stage: {who: check_form(scenes, forms[who]) for who in NAMES}
        for stage, forms in [("first", first), ("final", final)]
    }
    rows = {}
    changes = {who: Counter() for who in NAMES}
    disagreement = {"first": [], "final": []}
    mismatch = {who: [] for who in NAMES}
    witness_gaps = {who: [] for who in NAMES}
    for k, (target, anchors) in expected.items():
        rows[k] = {
            "expected": target,
            "first": [first[who][k][0] for who in NAMES],
            "final": [final[who][k][0] for who in NAMES],
            "expected_witnesses": anchors,
            "final_witnesses": [final[who][k][1] for who in NAMES],
        }
        for i, item in enumerate(ITEMS):
            pos = k + "." + item
            for stage in ("first", "final"):
                a, b = rows[k][stage]
                if a[i] != b[i]:
                    disagreement[stage].append(pos)
            for who in NAMES:
                before, after = first[who][k][0][i], final[who][k][0][i]
                if before != after:
                    changes[who][f"{item} {before}->{after}"] += 1
                if after != target[i]:
                    mismatch[who].append(pos)
                if anchors.get(item) != final[who][k][1].get(item):
                    witness_gaps[who].append(pos)
    return {
        "reviewer_order": NAMES,
        "item_order": ITEMS,
        "cases": len(scenes),
        "votes_per_review": len(scenes) * len(ITEMS),
        "citations": references,
        "changes": changes,
        "different_votes": disagreement,
        "final_vote_mismatch": mismatch,
        "final_witness_mismatch": witness_gaps,
        "physical_checks_match": not any(mismatch.values())
        and not any(witness_gaps.values())
        and not any(
            r["unmatched"] for phase in references.values() for r in phase.values()
        ),
        "semantic_review_required": True,
        "cases_by_label": rows,
    }


def report(root, *, write):
    scenes = validate_bundle(root, disclosed=True)
    first = collect(root, "first", scenes, write=False)
    final = collect(root, "final", scenes, write=write)
    expected = load(root / "control/expected.json")
    out = comparison(scenes, first, final, expected)
    if write:
        save(root / "control/comparison.json", out)
    return out


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "reveal", "report", "check"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.stage == "prepare":
        packet(args.root)
    elif args.stage == "reveal":
        reveal(args.root)
    else:
        print(
            json.dumps(
                report(args.root, write=args.stage == "report"),
                ensure_ascii=False,
                indent=2,
            )
        )
