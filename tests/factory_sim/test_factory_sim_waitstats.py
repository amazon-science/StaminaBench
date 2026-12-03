"""Wait statistics on hand-checked workloads: the counts of WAIT events and of jobs, the summed and the longest run
steps, a wait that becomes another one (curing racks), and a wait without run steps."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A1,W2,A1,W1,A1
    RELEASE at=0 name=bbb prio=5 route=A1,B1
"""
# aaa runs at 0 and cures from 1 to 3 (run steps 1 and 2); bbb runs at 1 and moves to B from 2 to 3 (run step 2). At 3
# both wake, aaa first as it began its wait first; aaa runs at 3, cures from 4 to 5 (run step 4) and runs at 5.
# CURE: 2 events of 1 job, 2 + 1 = 3 run steps, the longest 2. MOVE: 1 event, 1 run step.
EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
    "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
    "2 FINISH bbb A1", "2 WAIT bbb MOVE",
    "3 WAKE aaa", "3 QUEUE aaa A", "3 WAKE bbb", "3 QUEUE bbb B", "3 START aaa A1", "3 START bbb B1",
    "4 FINISH aaa A1", "4 WAIT aaa CURE", "4 FINISH bbb B1", "4 DONE bbb",
    "5 WAKE aaa", "5 QUEUE aaa A", "5 START aaa A1",
    "6 FINISH aaa A1", "6 DONE aaa",
    "END 6", "JOB aaa DONE 6 3 0", "JOB bbb DONE 4 2 1", "MACHINE A1 4 4", "MACHINE B1 1 1",
]


def spec(count, ticks, **core):
    return spec_of(stations=(1, 1), transfer=1, features={"waitstats": {"count": count, "ticks": ticks}}, **core)


def test_events_and_total_ticks():
    assert run(spec("EVENTS", "TOTAL"), WORKLOAD) == EVENTS + ["WAITS CURE 2 3", "WAITS MOVE 1 1"]


def test_jobs_and_longest_wait():
    assert run(spec("JOBS", "LONGEST"), WORKLOAD)[len(EVENTS):] == ["WAITS CURE 1 2", "WAITS MOVE 1 1"]


def test_wait_for_a_slot_becomes_a_cure():
    spec = spec_of(stations=(2,), features={"racks": {"slots": 1, "order": "FIFO", "full": "WAIT"},
                                            "waitstats": {"count": "EVENTS", "ticks": "TOTAL"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W3,A1
        RELEASE at=0 name=bbb prio=5 route=A1,W2,A1
    """)
    # Both run at 0 and finish at 1. aaa takes the only slot and cures until 4 (run steps 1, 2, 3); bbb waits for a
    # slot (run steps 1, 2, 3). At 4 aaa gives its slot back before it wakes, and bbb's cure starts: its RACK wait
    # gets no more run steps, its CURE wait has the run steps 4 and 5. CURE: 3 + 2 = 5, RACK: 3.
    assert out[:12] == ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
                        "0 START bbb A2", "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 FINISH bbb A2",
                        "1 WAIT bbb RACK", "4 WAIT bbb CURE", "4 WAKE aaa"]
    assert out[-2:] == ["WAITS CURE 2 5", "WAITS RACK 1 3"]
    longest = spec.with_param("waitstats", "ticks", "LONGEST")
    assert run(longest, """
        RELEASE at=0 name=aaa prio=5 route=A1,W3,A1
        RELEASE at=0 name=bbb prio=5 route=A1,W2,A1
    """)[-2:] == ["WAITS CURE 2 3", "WAITS RACK 1 3"]


def test_a_wait_without_run_steps():
    spec = spec_of(stations=(1,), features={"gather": {"sizes": [2, 2], "order": "ARRIVAL", "leftover": "GO"},
                                            "waitstats": {"count": "EVENTS", "ticks": "LONGEST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,G1,A1
        RELEASE at=1 name=bbb prio=5 route=A1,G1,A1
    """)
    # aaa runs at 0 and waits at the gather point from 1; bbb runs at 1 and completes the group at 2, so it does not
    # wait. aaa's GATHER wait has the run step of tick 1 only.
    assert out[-1] == "WAITS GATHER 1 1"
    out = run(spec.set(stations=(2,)), """
        RELEASE at=0 name=aaa prio=5 route=A1,G1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,G1,A1
    """)
    # Both run at 0 on A1 and A2 and finish at 1: aaa waits, and bbb completes the group in the same completion step,
    # so aaa wakes before the run step of tick 1. Its wait has no run step.
    assert "1 WAIT aaa GATHER" in out and out[-1] == "WAITS GATHER 1 0"


def test_no_wait_no_line():
    out = run(spec("EVENTS", "TOTAL"), "RELEASE at=0 name=aaa prio=5 route=A1")
    assert out[-1] == "MACHINE B1 0 0"


def test_smoke_and_witnesses():
    smoke(["waitstats"], n_specs=8, n_workloads=10)
    smoke(["waitstats", "racks", "transport", "hold", "fixtures", "stores", "gather", "ovens", "join", "outsourcing",
           "cancel", "buffers"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("waitstats")
    assert found.get("add", 0) >= 8, found
    assert found.get("The count of a `WAITS` line is", 0) >= 7, found
    assert found.get("The ticks of a `WAITS` line are", 0) >= 7, found
