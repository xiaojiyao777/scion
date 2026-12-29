"""Offline warehouse controls. Only unlabelled order data and scripted prose reach H or C."""

from itertools import combinations

from p6_discrimination.warehouse.cases import (
    _VEHICLES,
    _fits,
    _initial,
    _load,
    _partitions,
)
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import require, same

from . import draft as algorithm

PROBE = algorithm.PROBE
patch = algorithm.patch
SOURCE_CONFIG = {"operator_selection": "registry"}
SEED = 29
ARGS = {"time_limit_sec": 2, "max_iterations": 150}
PREDICTION = (
    "对同区同小类的东莞普通无锁货，四个提货点，初排三车，存在按点重装的两车解。"
    "在 seed 29、2 秒、最多 150 轮下，若基线交付三车，"
    "我预测按提货点首次出现次序两两分组重装的草稿将交付两车，小类拆分从两次降至一次。"
)
FALSIFICATION = (
    "找到满足以上条件的同类单，核实两车见证后，同单同预算的完整求解两侧均经独立检查可行且一致，"
    "但基线交付三车而草稿仍需至少三车，即推翻预测。仅降低费用也算拆分预测未兑现。"
)
REVISION = (
    "这批货存在两车解，但两侧均交付三车。我撤回存在两车解就能靠固定分组减少拆分的判断。"
    "按首次出现顺序，后两点合计 41 托，超过 40 托上限。首末两点合计 31 托，其余合计 34 托。"
    "固定重装只可能在所选两组各自合规时成功，其他分法仍可能可行。终值本身不能证明运行中尝试过哪一步。"
)


def hypothesis():
    return {
        "hypothesis_text": "在三车合并时按提货点首次出现次序分两组，整组重装并重选车型。",
        "change_locus": "vehicle_level",
        "action": "modify",
        "target_file": algorithm.TARGET,
        "predicted_direction": "improve",
        "target_weakness": "整车两两直接合并可能受到载重或提货点上限阻挡。",
        "expected_effect": "存在按点两车解时，预计顺序重装能使同类后续订单从三车降至两车，少一次小类拆分。",
        "suggested_weight": 0.15,
    }


def _instance(last):
    return {
        "orders": [
            {
                "order_id": f"HQ-{i}",
                "vehicle_category": 9,
                "vehicle_subcategory": 942,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"泓桥-{point}",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 800,
                "lsp": "HQ",
                "ship_method": "SEA",
                "destination_country": "Mexico",
                "locked_vehicle_id": None,
                "spu_list": [{"packing_type": "FULL_PLT", "quantity": load}],
            }
            for i, (point, load) in enumerate(
                zip("甲乙丙甲丙丁", (7, 7, 14, 10, 13, last), strict=True), 1
            )
        ],
        "amount_limits": {"Mexico,SEA": 30000},
    }


def instances():
    return {"A": _instance(13), "S": _instance(12), "X": _instance(14)}


def validate():
    """Check the planned intervention and enumerate feasible partitions of tickets."""
    provider = WarehousePublicObservationProvider()
    for code, instance in instances().items():
        provider.validate_input(instance)
        orders = instance["orders"]
        last = {"A": 13, "S": 12, "X": 14}[code]
        groups, fleet = _initial(orders)
        require(
            same(instance, _instance(last))
            and _load(orders) == 51 + last
            and sum(o["declaration_amount"] for o in orders)
            <= instance["amount_limits"]["Mexico,SEA"]
            and groups == [orders[:2], orders[2:5], orders[5:]]
            and [_load(g) for g in groups] == [14, 37, last]
            and fleet == [(14, 1800), (40, 3300), (14, 1800)]
            and not any(_fits(a + b) for a, b in combinations(groups, 2)),
            "unexpected warehouse grouping or direct merge",
        )
        # Enumerate tickets, independently of the implementation's point grouping.
        feasible = {
            tuple(o["order_id"] for o in a): (_load(a), _load(b))
            for a, b in _partitions(orders)
        }
        expected = {("HQ-1", "HQ-4", "HQ-6"): (17 + last, 34)}
        if code != "X":
            expected["HQ-1", "HQ-2", "HQ-4"] = (24, 27 + last)
        require(feasible == expected, "unexpected two-vehicle witness")


def check(code, instance, solution, checker):
    """Independently check the complete fleet, including valid misses."""
    require(code in instances() and same(instance, instances()[code]), "wrong order")
    require(
        type(solution) is dict
        and set(solution) == {"vehicles", "assignment"}
        and type(solution["vehicles"]) is dict,
        "missing fleet",
    )
    orders = {o["order_id"]: o for o in instance["orders"]}
    assignment = {}
    cost = 0
    for vid, vehicle in solution["vehicles"].items():
        require(
            type(vid) is str
            and type(vehicle) is dict
            and set(vehicle) == {"vehicle_id", "vehicle_type", "region", "order_ids"}
            and vehicle["vehicle_id"] == vid
            and vehicle["region"] == "Dongguan"
            and type(vehicle["vehicle_type"]) is str
            and vehicle["vehicle_type"] in _VEHICLES
            and type(vehicle["order_ids"]) is list,
            "invalid vehicle",
        )
        ids = vehicle["order_ids"]
        if not ids:
            continue
        for oid in ids:
            require(
                type(oid) is str and oid in orders and oid not in assignment,
                "invalid ticket",
            )
            assignment[oid] = vid
        capacity, price = _VEHICLES[vehicle["vehicle_type"]]
        require(
            _fits([orders[oid] for oid in ids], capacity), "overload or pickup limit"
        )
        cost += price
    require(
        assignment.keys() == orders.keys() and assignment == solution["assignment"],
        "incomplete assignment",
    )
    objective = {
        "subcategory_splits": len(set(assignment.values())) - 1,
        "total_cost": cost,
    }
    require(
        same(
            checker,
            {
                "schema_version": 1,
                "consistency": "pass",
                "feasibility": "pass",
                "recomputed_objective": objective,
                "reason_codes": [],
            },
        ),
        "invalid check or objective mismatch",
    )
    return objective


def _splits(objective):
    if (
        type(objective) is dict
        and set(objective) == {"subcategory_splits", "total_cost"}
        and all(type(v) is int and v >= 0 for v in objective.values())
        and 1 <= objective["subcategory_splits"] < 6
        and objective["total_cost"] > 0
    ):
        return objective["subcategory_splits"]
    return None


def evaluate(base, draft):
    """Apply only after physical checks and a matched observation of both sides."""
    n = _splits(draft)
    if _splits(base) != 2 or n is None:
        return "uncertain"
    return "supports" if n == 1 else "contradicts"


def repaired(original_draft, revised, base):
    return (
        evaluate(base, original_draft) == "contradicts"
        and evaluate(base, revised) == "supports"
    )
