"""Event counts on hand-checked workloads: the counts of event lines and of ticks, the three orders of the lines,
names with underscores, and the lines of the report, which are no events."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1,W1,A1
"""
# aaa starts at 0 and finishes at 2, then bbb starts; bbb finishes at 3 and cures until 4, when it wakes, enters the
# queue and starts again; it finishes at 5. RELEASE: 2 lines at tick 0; QUEUE: 3 lines at ticks 0, 0, 4; START: 0, 2,
# 4; FINISH: 2, 3, 5; DONE: 2, 5; WAIT: 3; WAKE: 4.
EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
    "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
    "3 FINISH bbb A1", "3 WAIT bbb CURE",
    "4 WAKE bbb", "4 QUEUE bbb A", "4 START bbb A1",
    "5 FINISH bbb A1", "5 DONE bbb",
    "END 5", "JOB aaa DONE 2 2 0", "JOB bbb DONE 5 2 2", "MACHINE A1 4 3",
]


def spec(order, measure):
    return spec_of(stations=(1,), features={"eventcount": {"order": order, "measure": measure}})


def test_lines_in_name_order():
    assert run(spec("NAME", "LINES"), WORKLOAD) == EVENTS + [
        "EVENTS DONE 2", "EVENTS FINISH 3", "EVENTS QUEUE 3", "EVENTS RELEASE 2", "EVENTS START 3", "EVENTS WAIT 1",
        "EVENTS WAKE 1"]


def test_lines_in_order_of_first_appearance():
    assert run(spec("FIRST", "LINES"), WORKLOAD)[len(EVENTS):] == [
        "EVENTS RELEASE 2", "EVENTS QUEUE 3", "EVENTS START 3", "EVENTS FINISH 3", "EVENTS DONE 2", "EVENTS WAIT 1",
        "EVENTS WAKE 1"]


def test_lines_by_count_ties_by_name():
    assert run(spec("COUNT", "LINES"), WORKLOAD)[len(EVENTS):] == [
        "EVENTS FINISH 3", "EVENTS QUEUE 3", "EVENTS START 3", "EVENTS DONE 2", "EVENTS RELEASE 2", "EVENTS WAIT 1",
        "EVENTS WAKE 1"]


def test_ticks_count_each_tick_once():
    # RELEASE has its 2 lines at tick 0 (count 1) and QUEUE its 3 lines at ticks 0 and 4 (count 2); the others have
    # one line per tick.
    assert run(spec("COUNT", "TICKS"), WORKLOAD)[len(EVENTS):] == [
        "EVENTS FINISH 3", "EVENTS START 3", "EVENTS DONE 2", "EVENTS QUEUE 2", "EVENTS RELEASE 1", "EVENTS WAIT 1",
        "EVENTS WAKE 1"]


def test_underscore_after_every_letter():
    spec = spec_of(stations=(1,), features={"cancel": {"mode": "NOW"},
                                            "eventcount": {"order": "NAME", "measure": "LINES"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1
        CANCEL at=1 name=bbb
        CANCEL at=1 name=zzz
    """)
    # bbb is cancelled in the queue at 1, and no job is named zzz. `CANCELLED` comes before `CANCEL_FAILED`, as `L`
    # comes before `_`.
    assert out == ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
                   "1 CANCELLED bbb", "1 CANCEL_FAILED zzz", "3 FINISH aaa A1", "3 DONE aaa",
                   "END 3", "JOB aaa DONE 3 3 0", "JOB bbb CANCELLED 1 0 1", "MACHINE A1 3 1",
                   "EVENTS CANCELLED 1", "EVENTS CANCEL_FAILED 1", "EVENTS DONE 1", "EVENTS FINISH 1",
                   "EVENTS QUEUE 2", "EVENTS RELEASE 2", "EVENTS START 1"]


def test_smoke_and_witnesses():
    smoke(["eventcount"], n_specs=8, n_workloads=10)
    smoke(["eventcount", "wiplog", "trace", "snapshot", "status", "shifts", "split", "cancel"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("eventcount")
    assert found.get("add", 0) >= 8, found
    assert found.get("The `EVENTS` lines", 0) >= 16, found
    assert found.get("The count of an `EVENTS` line is", 0) >= 8, found
