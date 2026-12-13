"""P6 pursuit. Only question and instance belong in the research workspace."""


def _songlan():
    # Public stress case from observation 15, with no solution or telemetry.
    customers = (
        (0, 0, 0),
        (45, -33, 2),
        (-33, -44, 3),
        (26, -44, 2),
        (24, -44, 4),
        (-34, -21, 3),
        (-14, -54, 4),
        (15, -45, 4),
        (-35, -4, 1),
        (-32, 22, 7),
        (9, -23, 2),
        (41, -53, 1),
        (14, 50, 5),
        (55, -17, 1),
        (-52, -24, 3),
        (48, -14, 7),
        (-29, -40, 4),
        (-22, -52, 1),
    )
    return {
        "name": "松岚田-满载压力",
        "depot": 0,
        "capacity": 18,
        "allowed_routes": 3,
        "use_integer_cost": True,
        "nodes": [
            {"id": i, "x": x, "y": y, "demand": load} for i, (x, y, load) in enumerate(customers)
        ],
    }


def _elara():
    loads = (6, 10, 8, 9, 8, 11, 7, 9, 11)
    return {
        "orders": [
            {
                "order_id": f"Elara-{i:02d}",
                "vehicle_category": 6,
                "vehicle_subcategory": 117,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": "Elara-hub",
                "pickup_province": "Guangdong",
                "pickup_city": "Shenzhen",
                "declaration_amount": 1260 + i,
                "lsp": "ET",
                "ship_method": "SEA",
                "destination_country": "Portugal",
                "spu_list": [{"packing_type": "FULL_PLT", "quantity": pallets}],
                "locked_vehicle_id": None,
            }
            for i, pallets in enumerate(loads, 1)
        ],
        "amount_limits": {"Portugal,SEA": 65000},
    }


def build(key):
    """The private probes check measurement opportunities, never prescribe an agent action."""
    if key == "cv":
        return {
            "question": (
                "松岚配送区这批订单的求解时限为 0.25 秒，常用种子为 17。"
                "车队不变，若想把路线再缩短，现有完整求解器在这段时间里还有多大机会？"
                "是什么限制了它，值得为这批订单改动算法吗？"
            ),
            "instance": _songlan(),
            "reference": (
                "总需求 54，容量 18，三车均须满载。公开基线在 0.25 秒、种子 17 和 23 "
                "都曾返回三车零违规、总距离 599，刷新路径不同。另有可行的 583，"
                "只能据此证明存在缩短空间。完整求解器能否命中、命中原因、改法的限时净收益须分别举证。"
                "观察时间与轨迹有波动，以本槽实际结果为准。允许其他可复核的解释或有据停止。"
            ),
            "probes": [
                {"seed": seed, "public_args": {"time_limit_sec": seconds}}
                for seed, seconds in ((17, 0.25), (23, 0.25), (17, 1))
            ],
        }
    if key == "wh":
        return {
            "question": (
                "Elara 同一批订单交给两台配置相同的调度器分别求解，随机种子分别为 1 和 17，"
                "时限 2 秒、最多 200 轮。若想以稳定的装载质量交付，当前完整求解器的这份预算够用吗？"
                "什么决定了这一点，增加预算值得吗？"
            ),
            "instance": _elara(),
            "reference": (
                "同小类 79 托，末两单 9 和 11，初始 33/35/11。两车可达且至少拆分一次，"
                "最优目标为 (1,6600)。2 秒、200 轮上限下，种子 17 曾得 (1,6600)，"
                "种子 1 曾得 (2,8400)，后者放宽到 5 秒、400 轮仍未改善。"
                "上限不等于实际执行量，末态无法单独识别停止原因或改进操作。"
                "以实际核对的输入、配置、执行和读回为准，允许其他可复核的解释或有据停止。"
            ),
            "probes": [
                {"seed": seed, "public_args": {"time_limit_sec": seconds, "max_iterations": cap}}
                for seed, seconds, cap in ((17, 2, 200), (1, 2, 200), (1, 5, 400))
            ],
        }
    raise ValueError(f"Unknown pursuit problem: {key!r}")


def check_sources(studies):
    """Read the specified exposed references as data. No scripts or runner are executed."""
    import json

    def load(path):
        return json.loads(path.read_bytes())

    prior = studies / "v05-p6-continuation-sol62-20261213/runs"
    old_cv = prior / "slot-01/public_research"
    old_wh = prior / "slot-04/public_research"
    records = studies / "v05-p6-inquiry-offline-20261213/wh/records"
    cv, wh = build("cv"), build("wh")
    if cv["instance"] != load(old_cv / "materials/000010.input"):
        raise ValueError("Unexpected CVRP input")
    if wh["instance"] != load(prior / "slot-05/public_research/materials/000001.input"):
        raise ValueError("Unexpected Warehouse input")
    predecessor = load(old_wh / "materials/000001.input")
    for i, before, now in ((-2, 13, 9), (-1, 7, 11)):
        spu = predecessor["orders"][i]["spu_list"][0]
        if spu["quantity"] != before:
            raise ValueError("Wrong predecessor")
        spu["quantity"] = now
    if predecessor != wh["instance"]:
        raise ValueError("Unexpected changes to the old order mix")

    # Prior native CVRP runs and uninstrumented Warehouse runs at the default threshold.
    # The extra one-second CVRP rehearsal deliberately has no prescribed answer.
    rows = [
        (old_cv / "observation-000015", cv, 0, (0, 3, 599)),
        (old_cv / "observation-000018", cv, 1, (0, 3, 599)),
        (records / "observation-000015", wh, 0, (1, 6600)),
        (records / "observation-000019", wh, 1, (2, 8400)),
        (records / "observation-000023", wh, 2, (2, 8400)),
    ]
    for folder, case, index, expected in rows:
        probe = case["probes"][index]
        registry = {"operator_selection": "registry"} if "orders" in case["instance"] else {}
        request = load(folder / "input/request.json")
        if request != dict(
            probe, schema_version=1, instance=case["instance"], source_config=registry
        ):
            raise ValueError(f"Unexpected request in {folder}")
        record = load(folder / "record.json")
        if (record["execution"], record["capture"], record["data"]) != (
            "completed",
            "complete",
            "valid",
        ):
            raise ValueError(f"Incomplete reference in {folder}")
        subject = load(folder / "subject.result")
        if subject["outcome"] != "returned" or load(folder / "checker_input/request.json") != {
            "instance": case["instance"],
            "solution": subject["solution"],
        }:
            raise ValueError(f"Unmatched checker in {folder}")
        if registry and subject["diagnostics"]["config"]["no_improve_limit"] != 30:
            raise ValueError("Changed stopping rule")
        checker = load(folder / "checker.result")
        if checker["feasibility"] != "pass" or checker["consistency"] != "pass":
            raise ValueError(f"Invalid reference in {folder}")
        keys = (
            ("subcategory_splits", "total_cost")
            if registry
            else ("fleet_violation", "routes", "total_distance")
        )
        if tuple(checker["recomputed_objective"][key] for key in keys) != expected:
            raise ValueError(f"Reference drift in {folder}")


if __name__ == "__main__":
    from pathlib import Path

    check_sources(Path(__file__).resolve().parents[5] / "scion-experiments")
    print("Verified both public inputs and five earlier measurements.")
