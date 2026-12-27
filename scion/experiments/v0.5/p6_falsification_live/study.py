"""Fixed author positions and conditional pairs. No model or provider imports."""

import json
import subprocess
import sys
from pathlib import Path
from random import Random

import inquiry_plan as template
from new_orders import BLOCKS, public_inputs, read_batch
from p6_falsification_live.cvrp import author
from p6_falsification_live.cvrp import cases as delivery
from p6_falsification_live.warehouse import cases as loading
from pilot_plan import BASE, PYTHON, REPO, encode, environment, require, save
from stop_policy import check_plan, storage_stop
from tools.p6_loop_evidence import read, same

HERE = Path(__file__).resolve().parent
ROOT = BASE / "v05-p6-falsification-sol62-20261227"
CHECK = BASE / "v05-p6-falsification-check-20261227"
REVIEW = BASE / "v05-p6-falsification-review-20261227"
REV = "b3823fad819f52e482aa27091da6ad15ce5165bd"
RUNTIME = ["scion/scion", "surrogate", "scion/tools/p6_shared_proxy.py"]
SEED = "p6-falsification-20261227"
TASKS = {"cv": delivery, "wh": loading}
GROUPS = ("cv-plain", "wh-guide", "cv-guide", "wh-plain")
AUTHORS = GROUPS + ("cv-guide", "wh-plain", "cv-plain", "wh-guide")
SUFFIX = (
    "本次订单是当前公开材料中的 materials/000001.input。"
    "研究方向、如何取证和是否提交算法实现由你决定。也可以说明依据并结束研究。"
)


def allocation():
    for group in AUTHORS:
        yield group, "prior", None
    rng = Random(SEED)
    leading = {k: bool(rng.randrange(2)) for k in TASKS}
    for group in GROUPS:
        first = leading[group[:2]]
        leading[group[:2]] = not first
        for visible in (first, not first):
            yield group, "current", visible


def plan(root):
    """Rebuild every task, CLI path and import from the same investigation template."""
    schedule = template.plan(root)
    rows = schedule["sequential_runs"]
    schedule.update(
        study=root.name,
        scope="autonomous falsification and conditional note reception",
        review_seed=SEED,
        framework_git_revision=REV,
    )
    for row, (group, role, visible) in zip(rows, allocation(), strict=True):
        key, author_arm = group.split("-")
        problem = BLOCKS[key]
        config = root / "inputs" / problem
        row.update(
            problem=problem, environment=environment(root, config / "formal-data")
        )
        prior = role == "prior"
        arm = author_arm if prior else "plain"
        fixture = root / "fixtures" / key / role
        ref = row["run_ref"]
        argv = row["argv"]
        if row["imported"]:
            i = argv.index("--research-materials")
            del argv[i : i + 2]
        library = None if prior else str(root / "operator/pairs" / ref)
        if not prior:
            argv[-2:-2] = ["--research-materials", library]
        for k, path in {
            "--protocol": config / "open-protocol.yaml",
            "--split": config / "split.yaml",
            "--seeds": config / "seeds.yaml",
            "--problem": fixture / "problem-v1.yaml",
            "--source-tree": fixture / "tree",
            "--public-research": root / f"inputs/{arm}.json",
        }.items():
            argv[argv.index(k) + 1] = str(path)
        module = TASKS[key]
        question = (
            (author if key == "cv" else module).QUESTION if prior else module.B_QUESTION
        )
        row.update(
            pair=group,
            role=role,
            condition=role,
            arm=arm,
            visible=visible,
            previous_library=library,
            imported=not prior,
            initial_tree_ref=str(fixture / "tree"),
            question=question + SUFFIX,
            authors=[f"slot-{n:02}" for n, g in enumerate(AUTHORS, 1) if g == group],
        )
    check_plan(schedule)
    return schedule


def orders(rehearsal):
    if rehearsal:
        # Only already exposed positions for the scripted CLI. No live research input.
        return public_inputs(
            read_batch(template.CHECK / "carrier02/private/batch.json"), "rehearsal"
        )
    return {
        k: {
            "problem": BLOCKS[k],
            "prior": [(author if k == "cv" else m).instances()["A"]],
            "current": [m.successor()],
        }
        for k, m in TASKS.items()
    }


def expected(root, rehearsal):
    """The archived runtime subtrees must be identical at both Git revisions."""
    require(
        not subprocess.check_output(
            ["git", "diff", "--name-only", template.REV, REV, "--", *RUNTIME], cwd=REPO
        ),
        "runtime drift",
    )
    fixtures = orders(rehearsal)
    yield root / "private/orders.json", encode(fixtures)
    for path, body in template.expected(root, fixtures):
        rel = path.relative_to(root)
        if rel.parts[0] in ("private", "questions", "run-plan.json"):
            continue
        if rel.parts[0] == "inputs" and path.stem in template.ARMS:
            if path.stem == "base":
                for arm in ("plain", "guide"):
                    config = dict(
                        json.loads(body),
                        matched_observations=True,
                        public_abandon_note=True,
                        counterevidence_guidance=arm == "guide",
                    )
                    yield root / f"inputs/{arm}.json", encode(config)
            continue
        yield path, body
    schedule = plan(root)
    yield root / "run-plan.json", encode(schedule)
    refs = []
    for row in schedule["sequential_runs"]:
        refs.append(row["run_ref"])
        yield (
            root / "questions" / (refs[-1] + ".json"),
            encode({"current_question": row["question"], "observations": []}),
        )
    Random(f"review/{SEED}").shuffle(refs)
    yield root / "private/mapping.json", encode({"review_order": refs})


def verify(root):
    require(
        (root == ROOT or root.parent == CHECK)
        and root.resolve() == root
        and not root.stat().st_mode & 0o077,
        "unexpected study root",
    )
    listed = set()
    for path, body in expected(root, root != ROOT):
        require(
            path.resolve() == path
            and path.stat().st_nlink == 1
            and path.read_bytes() == body,
            f"changed input {path.name}",
        )
        listed.add(path)
    for name in ("source", "inputs", "fixtures", "questions"):
        for path in (root / name).rglob("*"):
            require(
                not path.is_symlink() and (path.is_dir() or path in listed),
                "foreign input",
            )
    require(same(read(root, "run-plan.json"), plan(root)), "schedule")
    return read(root, "private/orders.json")


def prepare(root):
    require(sys.executable == PYTHON and sys.version_info[:2] == (3, 12), "interpreter")
    require(root == ROOT or root.parent == CHECK, "wrong root")
    require(not storage_stop(root.parent, "prelaunch"), "storage")
    root.mkdir(mode=0o700)
    (root / "tmp").mkdir()
    for path, body in expected(root, root != ROOT):
        save(path, body)
    return verify(root)
