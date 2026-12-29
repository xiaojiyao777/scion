"""Canonical identity and allowed changes for the Chengsha follow-up only."""

from tools.p6_loop_evidence import same


def canonical(data):
    if type(data) is not dict or type(data.get("nodes")) is not list:
        return None
    normalized = []
    for node in data["nodes"]:
        if type(node) is not dict or type(node.get("id")) is not int:
            return None
        coords = {}
        for axis in ("x", "y"):
            value = node.get(axis)
            if type(value) not in (int, float) or value % 1:
                return None
            coords[axis] = int(value)
        normalized.append(dict(node, **coords))
    return dict(data, name="", nodes=sorted(normalized, key=lambda n: n["id"]))


def changed(instance, main):
    actual, expected = canonical(instance), canonical(main)
    if not actual or not expected or len(actual["nodes"]) != len(expected["nodes"]):
        return False
    changes = 0
    for old, new in zip(expected["nodes"], actual["nodes"], strict=True):
        for axis in ("x", "y"):
            if old[axis] != new[axis]:
                if old["id"] == main["depot"] or abs(old[axis] - new[axis]) > 40:
                    return False
                changes += 1
                old[axis] = new[axis]
    return changes == 1 and same(actual, expected)
