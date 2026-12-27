"""Offline Warehouse comparison of the host's registry rewrite on a modify action."""

import yaml


def synchronized_registry(base, expected, draft):
    """Allow only the existing export representation, with all selections unchanged."""
    name = "registry.yaml"
    if (
        draft.turn.approved.get("action") != "modify"
        or base.condition["source_config"] != {"operator_selection": "registry"}
        or name not in base.subject
        or expected.get(name) != base.subject[name]
        or base.subject == expected
        or set(expected) != set(draft.subject)
        or any(draft.subject[p] != body for p, body in expected.items() if p != name)
    ):
        return False
    try:
        data = yaml.safe_load(base.subject[name])
    except yaml.YAMLError:
        return False
    if type(data) is not dict or data.keys() != {"operators"} or type(data["operators"]) is not list:
        return False
    names = set()
    for row in data["operators"]:
        if type(row) is not dict:
            return False
        row.setdefault("category", "")
        keys = {"name", "class_name", "category", "file_path"}
        if (
            row.keys() != keys | {"weight"}
            or any(type(row[k]) is not str for k in keys)
            or row["name"] in names
            or type(row["weight"]) not in (int, float)
            or round(row["weight"], 6) != row["weight"]
        ):
            return False
        names.add(row["name"])
    return bool(names) and yaml.safe_dump(data, default_flow_style=False).encode() == draft.subject[name]
