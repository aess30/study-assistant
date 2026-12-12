import pytest

from study_assistant import grades as G
from study_assistant.models import Evaluation


def ev(*weights):
    return [Evaluation(f"E{i}", "c", f"Eval {i}", w) for i, w in enumerate(weights, start=1)]


def test_nothing_graded():
    st = G.standing(ev(50, 50), {})
    assert st.current is None and st.needed == 10 and (st.worst, st.best) == (0, 20)
    assert st.status == "at risk" or st.status == "on track"


def test_weighted_average_and_needed():
    st = G.standing(ev(5, 10, 85), {"E1": 16, "E2": 12})
    assert st.current == 13.33 and st.needed == 9.41 and st.status == "on track"
    assert (st.worst, st.best) == (2, 19)


def test_at_risk():
    st = G.standing(ev(40, 60), {"E1": 6})
    assert st.needed == 12.67 and st.status == "at risk"


def test_already_passed():
    st = G.standing(ev(60, 40), {"E1": 20})
    assert st.status == "already passed" and st.worst == 12 and st.needed <= 0


def test_exactly_reaching_target_counts_as_passed():
    st = G.standing(ev(50, 50), {"E1": 20})
    assert st.worst == 10 and st.status == "already passed"


def test_cannot_reach():
    st = G.standing(ev(80, 20), {"E1": 5})
    assert st.status == "cannot reach it" and st.best == 8 and st.needed > 20


def test_all_graded_passed_and_failed():
    assert G.standing(ev(50, 50), {"E1": 10, "E2": 10}).status == "passed"
    st = G.standing(ev(50, 50), {"E1": 9, "E2": 10})
    assert st.status == "failed" and st.worst == st.best == 9.5 and st.needed is None


def test_custom_target():
    st = G.standing(ev(50, 50), {"E1": 14}, target=16)
    assert st.needed == 18 and "reach 16" in st.message


def test_weights_not_100_use_their_sum():
    st = G.standing(ev(30, 30), {"E1": 12})          # weights add up to 60
    assert st.needed == 8 and st.worst == 6


def test_zero_weight_and_bad_values():
    with pytest.raises(ValueError):
        G.standing(ev(0, 0), {})
    with pytest.raises(ValueError):
        G.standing(ev(50, 50), {"E1": 21})
    with pytest.raises(ValueError):
        G.standing(ev(50, 50), {}, target=0)


def test_store_round_trip(tmp_path):
    f = tmp_path / "data" / "grades.json"
    G.save(f, "rw-101", {"E1": 15.5}, {"E2": 30})
    G.save(f, "other", {"E1": 9}, {})
    assert G.load(f, "rw-101") == ({"E1": 15.5}, {"E2": 30})
    assert G.load(f, "missing") == ({}, {})
    with pytest.raises(ValueError):
        G.save(f, "rw-101", {"E1": 25}, {})
    f.write_text("not json")
    assert G.load(f, "rw-101") == ({}, {})
