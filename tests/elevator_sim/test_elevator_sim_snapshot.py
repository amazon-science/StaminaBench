"""Status (snapshot): the command STATUS, on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=0 name=bbb from=0 to=2
    CALL at=1 name=ccc from=4 to=1
    STATUS at=2
    CALL at=2 name=ddd from=4 to=6
    STATUS at=3
"""


def status_lines(out):
    return [line for line in out if " STATUS " in line or " WAITING " in line]


def _run(order, waiting):
    spec = spec_of(starts=(0, 7, 0), features={"snapshot": {"order": order, "waiting": waiting}})
    return run(spec, WORKLOAD)


def test_status_boarding_order_and_floor_lines():
    # Tick 0: A gets 0 UP and opens at its floor (UP). Tick 1: ccc calls at 4 DOWN, B is nearer (3) and gets it; aaa
    # and bbb board A, which closes and departs UP; B departs 7 DOWN toward 4. Tick 2, motion: A reaches 1 and B
    # reaches 6, both go on. The STATUS of tick 2 comes before ddd's CALL in file order, so ddd is not there yet:
    # A is MOVING at 1 UP with aaa,bbb (boarding order) and no calls; B MOVING at 6 DOWN with the call 4D; only ccc
    # waits, at 4. ddd then calls at 4 UP and B (distance 2 against 3) gets it. Tick 3, motion: A reaches 2 and opens
    # (bbb's destination, UP since 5 is beyond), bbb alights; B reaches 5 and goes on. The STATUS of tick 3 shows A
    # OPEN at 2 UP with aaa, B with 4U,4D (U before D at the same floor), and floor 4 with ccc,ddd in waiting order.
    out = _run("BOARDING", "FLOOR")
    assert out[out.index("2 STATUS A MOVING 1 UP aaa,bbb -") + 3] == "2 CALL ddd 4 UP"
    assert status_lines(out) == [
        "2 STATUS A MOVING 1 UP aaa,bbb -", "2 STATUS B MOVING 6 DOWN - 4D", "2 WAITING 4 ccc",
        "3 STATUS A OPEN 2 UP aaa -", "3 STATUS B MOVING 5 DOWN - 4U,4D", "3 WAITING 4 ccc,ddd",
    ]


def test_status_nearest_order_and_call_lines():
    # The same run. At tick 2, A is at floor 1: bbb's destination 2 is at distance 1 and aaa's 5 at distance 4, so
    # bbb comes first. The CALL lines are per floor and direction, UP first, with the car of the hall call.
    out = _run("NEAREST", "CALL")
    assert status_lines(out) == [
        "2 STATUS A MOVING 1 UP bbb,aaa -", "2 STATUS B MOVING 6 DOWN - 4D", "2 WAITING 4 DOWN B ccc",
        "3 STATUS A OPEN 2 UP aaa -", "3 STATUS B MOVING 5 DOWN - 4U,4D", "3 WAITING 4 UP B ddd",
        "3 WAITING 4 DOWN B ccc",
    ]


def test_status_with_service_and_weights():
    # B goes out of service at once at tick 0 (idle, no riders) until tick 5. aaa (80 kg) calls at 0, A gets 0 UP and
    # opens at 0. The STATUS of tick 1 comes before the doors step: aaa still waits, its call is A's. Tick 1: aaa
    # boards, A closes and departs; at tick 2, A reaches 1 and goes on, with a load of 80. A reaches 3 at tick 4, opens
    # (NONE), aaa alights, A closes. B comes back at the start of the commands step of tick 5, so the STATUS of
    # tick 5 sees it IDLE, with the direction NONE. The STATUS at tick 5 keeps the run going: it ends at 6.
    spec = spec_of(starts=(0, 7, 0), features={"service": {"mode": "NOW"},
                                               "weights": {"limit": 200, "default": 70, "mode": "SKIP"},
                                               "snapshot": {"order": "BOARDING", "waiting": "CALL"}})
    out = run(spec, """
        SERVICE at=0 car=B ticks=5
        CALL at=0 name=aaa from=0 to=3 kg=80
        STATUS at=1
        STATUS at=2
        STATUS at=5
    """)
    assert status_lines(out) == [
        "1 STATUS A OPEN 0 UP - 0U 0", "1 STATUS B OUT 7 NONE - - 0", "1 WAITING 0 UP A aaa",
        "2 STATUS A MOVING 1 UP aaa - 80", "2 STATUS B OUT 7 NONE - - 0",
        "5 STATUS A IDLE 3 NONE - - 0", "5 STATUS B IDLE 7 NONE - - 0",
    ]
    assert out[out.index("5 BACK B") + 1] == "5 STATUS A IDLE 3 NONE - - 0"
    assert "END 6" in out


def test_snapshot_smoke_and_witnesses():
    smoke(["snapshot", "patience", "service", "weights"], n_specs=6, n_workloads=10)
    found = witnessed_changes("snapshot", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("A `STATUS` line", "A STATUS command"):
        assert found.get(key, 0) >= 4, found
