"""Histograms (histogram), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# The PASSENGER lines of this run (see test_elevator_sim_carstats.py): aaa DONE at 4, wait 1, ride 3; bbb DONE at
# 6, wait 1, ride 5; ccc (created at tick 2) DONE at 9, wait 2, ride 5. Trip times: 4, 6 and 7.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# aaa: DONE at 10, wait 5 (tick 0 at floor 0, ticks 3 to 6 at floor 2), ride 5 (ticks 1, 2 in A, 7 to 9 in B), trip
# 10. bbb: LEFT at 0 (it gives up in the tally step of tick 0), wait 1, ride 0, trip 0.
MODELS = """
    CALL at=0 name=aaa from=0 to=5 patience=20
    CALL at=0 name=bbb from=6 to=7 patience=1
    SERVICE at=2 car=A ticks=3
"""


def histogram_lines(out):
    return [line for line in out if line.split()[0] in ("WAITS", "RIDES", "TRIPS")]


def params(form, who, bounds=(2, 4, 8)):
    return {"bounds": bounds, "form": form, "who": who}


def test_buckets_of_the_core_run():
    # Buckets 0-1, 2-3, 4-7, 8 or more. Waits 1, 1, 2; rides 3, 5, 5; trips 4, 6, 7.
    out = run(spec_of(starts=(0, 7, 0), features={"histogram": params("BUCKETS", "DONE")}), CORE)
    assert out[-3:] == ["WAITS 2 1 0 0", "RIDES 0 1 2 0", "TRIPS 0 0 3 0"]


def test_cumulative_counts():
    # Less than 2, less than 4, less than 8, and all three passengers.
    out = run(spec_of(starts=(0, 7, 0), features={"histogram": params("CUMULATIVE", "ALL")}), CORE)
    assert histogram_lines(out) == ["WAITS 2 3 3 3", "RIDES 0 1 3 3", "TRIPS 0 0 3 3"]


def test_who_counts_with_a_passenger_who_left():
    spec = spec_of(starts=(0, 7, 0), features={"patience": {"limit": 9, "counts": "ALL"}, "service": {"mode": "NOW"},
                                               "histogram": params("BUCKETS", "DONE")})
    out = run(spec, MODELS)
    assert "PASSENGER aaa DONE 10 5 5" in out and "PASSENGER bbb LEFT 0 1 0" in out
    # DONE: only aaa, whose times 5, 5 and 10 fall in the third, third and fourth buckets.
    assert histogram_lines(out) == ["WAITS 0 0 1 0", "RIDES 0 0 1 0", "TRIPS 0 0 0 1"]
    # ALL: bbb too, with 1, 0 and 0 in the first bucket.
    out = run(spec.with_param("histogram", "who", "ALL"), MODELS)
    assert histogram_lines(out) == ["WAITS 1 0 1 0", "RIDES 1 0 1 0", "TRIPS 1 0 0 1"]
    # CUMULATIVE with ALL: less than 2, 4, 8, and both.
    out = run(spec.with_param("histogram", "who", "ALL").with_param("histogram", "form", "CUMULATIVE"), MODELS)
    assert histogram_lines(out) == ["WAITS 1 1 2 2", "RIDES 1 1 2 2", "TRIPS 1 1 1 2"]


def test_other_bounds():
    # Bounds 1, 5, 6: waits 1, 1, 2 are all in 1-4; rides 3 (1-4), 5 and 5 (5); trips 4 (1-4), 6, 7 (6 or more).
    out = run(spec_of(starts=(0, 7, 0), features={"histogram": params("BUCKETS", "DONE", (1, 5, 6))}), CORE)
    assert histogram_lines(out) == ["WAITS 0 3 0 0", "RIDES 0 1 2 0", "TRIPS 0 1 0 2"]


def test_histogram_smoke_and_witnesses():
    smoke(["histogram", "patience", "service", "weights"], n_specs=6, n_workloads=10)
    found = witnessed_changes("histogram", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The histograms", 0) >= 5, found
    assert found.get("The bounds of the histograms are", 0) >= 4, found
