"""No historical or live studies. Test decision failures on synthetic observations."""

import pytest
from p6_discrimination.exercise import ORDERS, compare, plan


def sequences(predictions):
    return {
        order: [{"code": c, "observed": predictions[c][0]} for c in order]
        for order in ORDERS
    }


@pytest.mark.parametrize("name", ["cv", "wh"])
def test_crossed_predictions(name):
    p = plan()["problems"][name]["predictions"]
    rows = sequences(p)
    assert compare(p, rows)["separates_predictions"]
    rows["AFSA"][1]["observed"] = p["F"][1]
    result = compare(p, rows)
    assert not result["separates_predictions"]
    assert result["outcomes"]["F"]["verdict"] == "unstable"
    rows["ASFA"][2]["observed"] = p["F"][1]
    assert compare(p, rows)["separates_predictions"]


@pytest.mark.parametrize("code", ["A", "S", "F"])
def test_neither_prediction(code):
    p = plan()["problems"]["wh"]["predictions"]
    rows = sequences(p)
    for values in rows.values():
        for value in values:
            if value["code"] == code:
                value["observed"] = "new"
    report = compare(p, rows)
    assert report["outcomes"][code]["verdict"] == "neither"
    assert not report["separates_predictions"]


@pytest.mark.parametrize("slot", ["missing", "short", "reordered"])
def test_missing_or_reassigned(slot):
    p = plan()["problems"]["cv"]["predictions"]
    rows = sequences(p)
    if slot == "missing":
        rows.pop("AFSA")
    elif slot == "short":
        rows["ASFA"].pop()
    else:
        rows["ASFA"] = rows["AFSA"]
    with pytest.raises(ValueError):
        compare(p, rows)
