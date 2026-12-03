"""Line order on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    CALL at=0 name=aaa from=0 to=6
    CALL at=0 name=bbb from=0 to=2
    CALL at=0 name=ccc from=0 to=4
"""


def lineorder_run(order, vip=False):
    features = {"lineorder": {"order": order}}
    workload = WORKLOAD
    if vip:
        features = {"vip": {"mode": "FIRST"}, **features}
        workload = workload.replace("to=6", "to=6 vip=1")
    spec = spec_of(capacity=2, starts=(0, 7, 0), features=features)
    return run(spec, workload)


def test_near_far_and_last():
    # Three passengers wait at the lobby to go UP, trips 6 (aaa, waiting number 1), 2 (bbb, 2) and 4 (ccc, 3); A
    # opens there at tick 0 and has room for 2 at tick 1. NEAR: bbb then ccc; bbb overtakes aaa, and ccc overtakes
    # aaa, who is still waiting: 2 overtakes. FAR: aaa (no one before it), then ccc, who overtakes bbb: 1. LAST: ccc
    # overtakes aaa and bbb (2), then bbb overtakes aaa (1): 3. The passenger left behind boards later alone, with
    # nobody waiting before it: no more overtakes.
    near = lineorder_run("NEAR")
    assert near[5:7] == ["1 BOARD bbb A", "1 BOARD ccc A"] and near[-1] == "OVERTAKES 2", near
    far = lineorder_run("FAR")
    assert far[5:7] == ["1 BOARD aaa A", "1 BOARD ccc A"] and far[-1] == "OVERTAKES 1", far
    last = lineorder_run("LAST")
    assert last[5:7] == ["1 BOARD ccc A", "1 BOARD bbb A"] and last[-1] == "OVERTAKES 3", last


def test_near_whole_run():
    # NEAR in full: bbb and ccc board at tick 1; aaa has no room and its call loses A when A closes (keep off). At
    # tick 2 A, having reached 1, is nearer than B and gets the call again. A delivers bbb at 2 (tick 3) and ccc at 4
    # (tick 5, opening DOWN for its call of 0), comes back to 0 at tick 9 (its call in the opposite direction, no work
    # beyond) and opens with UP; aaa boards at 9 and arrives at 6 at tick 15.
    assert lineorder_run("NEAR") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD bbb A", "1 BOARD ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "3 OPEN A 2 UP", "3 ALIGHT bbb A", "3 CLOSE A 2", "3 DEPART A 2 UP",
        "5 OPEN A 4 DOWN", "5 ALIGHT ccc A", "5 CLOSE A 4", "5 DEPART A 4 DOWN",
        "9 OPEN A 0 UP", "9 BOARD aaa A", "9 CLOSE A 0", "9 DEPART A 0 UP",
        "15 OPEN A 6 NONE", "15 ALIGHT aaa A", "15 CLOSE A 6",
        "END 16", "PASSENGER aaa DONE 15 9 6", "PASSENGER bbb DONE 3 1 2", "PASSENGER ccc DONE 5 1 4",
        "CAR A 6 14 5", "CAR B 7 0 0", "OVERTAKES 2",
    ]


def test_vip_first_then_line_order():
    # With VIP first, the VIP aaa tries first, then the others in line order (NEAR): bbb. Nobody with a smaller
    # waiting number is still waiting when either boards: 0 overtakes at tick 1.
    out = lineorder_run("NEAR", vip=True)
    assert out[5:7] == ["1 BOARD aaa A", "1 BOARD bbb A"], out


def test_lineorder_smoke_and_witnesses():
    smoke(["lineorder", "vip", "groups", "wheelchair", "weights", "wrongway"], n_specs=8, n_workloads=10)
    found = witnessed_changes("lineorder", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert sum(v for k, v in found.items() if k.startswith("In line order")) >= 6, found
