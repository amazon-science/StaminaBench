"""Call log (callog), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# A at 0 and B at 7. The call 0 UP goes on at tick 0 (aaa; bbb joins it); A opens there at tick 0 and aaa and bbb
# board at tick 1, bbb last. The call 5 DOWN goes on at tick 2 (ccc); B opens there at tick 4 and ccc boards.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# Capacity 2, both cars at 0, keep off. 0 UP goes on at tick 0 with aaa, bbb and ccc; A opens at tick 0, aaa and
# bbb board at tick 1, ccc has no room, A closes and the call, still on, loses A. At tick 2 the call goes to B
# (distance 0 against 1), which opens at 0; ccc boards it at tick 3 and the call goes off.
FULL = """
    CALL at=0 name=aaa from=0 to=2
    CALL at=0 name=bbb from=0 to=3
    CALL at=0 name=ccc from=0 to=4
"""


def callog(at, **core):
    core.setdefault("starts", (0, 7, 0))
    return spec_of(**core, features={"callog": {"at": at}})


def log(out):
    return [line for line in out if " SERVED " in line or line.startswith("CALLOG ")]


def test_served_when_the_last_passenger_boards():
    # LAST: 0 UP is served after bbb's BOARD at tick 1, 1 − 0 = 1 tick after it went on; 5 DOWN after ccc's BOARD
    # at tick 4, 4 − 2 = 2 ticks. Each direction had one call go on.
    out = run(callog("LAST"), CORE)
    assert out[out.index("1 BOARD aaa A"):out.index("1 CLOSE A 0")] == [
        "1 BOARD aaa A", "1 BOARD bbb A", "1 SERVED 0 UP A 1"]
    assert log(out) == ["1 SERVED 0 UP A 1", "4 SERVED 5 DOWN B 2", "CALLOG UP 1 1 1 1", "CALLOG DOWN 1 1 2 2"]


def test_served_at_the_first_boarding():
    # FIRST: 0 UP is served right after aaa's BOARD, before bbb boards; bbb's BOARD writes nothing.
    out = run(callog("FIRST"), CORE)
    assert out[out.index("1 BOARD aaa A"):out.index("1 CLOSE A 0")] == [
        "1 BOARD aaa A", "1 SERVED 0 UP A 1", "1 BOARD bbb A"]
    assert log(out)[2:] == ["CALLOG UP 1 1 1 1", "CALLOG DOWN 1 1 2 2"]


def test_a_call_served_by_two_cars():
    # LAST: the call goes off when ccc boards B at tick 3: 3 − 0 = 3, with car B. FIRST: it is served when aaa boards
    # A at tick 1, and ccc's BOARD at tick 3 writes nothing.
    full = dict(starts=(0, 0, 0), capacity=2)
    out = run(callog("LAST", **full), FULL)
    assert "2 ASSIGN 0 UP B" in out and "3 BOARD ccc B" in out
    assert log(out) == ["3 SERVED 0 UP B 3", "CALLOG UP 1 1 3 3", "CALLOG DOWN 0 0 0 0"]
    assert log(run(callog("FIRST", **full), FULL)) == ["1 SERVED 0 UP A 1", "CALLOG UP 1 1 1 1",
                                                       "CALLOG DOWN 0 0 0 0"]


def test_a_call_that_goes_off_without_boarding_goes_on_again():
    # ddd (patience 1) puts 6 UP on at tick 0, B departs from 7 for it, and ddd gives up in the tally step: the call
    # goes off without being served, and B halts at 6 at tick 1. eee puts 6 UP on again at tick 3; B, idle at 6,
    # gets it and opens; eee boards at tick 4: served 4 − 3 = 1 tick after the call went on the second time. The
    # call went on twice.
    spec = callog("LAST").with_feature("patience", {"limit": 9, "counts": "ALL"})
    workload = """
        CALL at=0 name=ddd from=6 to=7 patience=1
        CALL at=3 name=eee from=6 to=7
    """
    out = run(spec, workload)
    assert "0 GIVEUP ddd 6" in out and "1 HALT B 6" in out
    assert log(out) == ["4 SERVED 6 UP B 1", "CALLOG UP 2 1 1 1", "CALLOG DOWN 0 0 0 0"]
    assert log(run(spec.with_param("callog", "at", "FIRST"), workload)) == log(out)


def test_a_balking_passenger_puts_the_call_on():
    # Balk with limit 2, counting every waiting passenger of the floor. aaa and bbb put 3 DOWN on at tick 0; ccc is
    # the first passenger of 3 UP, so its CALL event puts 3 UP on, and it balks right after, as 2 others wait there:
    # 3 UP goes off at once, not served. A (car order, both cars at 0) gets 3 DOWN, departs UP, and stops at 3 at tick
    # 3 for its call in the opposite direction, with no work beyond; aaa and bbb board at tick 3: 3 − 0 = 3.
    spec = callog("LAST", starts=(0, 0, 0)).with_feature("balk", {"limit": 2, "count": "ALL"})
    workload = """
        CALL at=0 name=aaa from=3 to=1
        CALL at=0 name=bbb from=3 to=0
        CALL at=0 name=ccc from=3 to=5
    """
    out = run(spec, workload)
    assert out[:4] == ["0 CALL aaa 3 DOWN", "0 CALL bbb 3 DOWN", "0 CALL ccc 3 UP", "0 BALK ccc 3"]
    assert log(out) == ["3 SERVED 3 DOWN A 3", "CALLOG UP 1 0 0 0", "CALLOG DOWN 1 1 3 3"]


def test_callog_smoke_and_witnesses():
    smoke(["callog", "patience", "service", "weights", "balk", "redirect", "stairs", "cancel"], n_specs=6,
          n_workloads=10)
    found = witnessed_changes("callog", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A hall call is", 0) >= 5, found
