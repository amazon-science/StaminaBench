"""Gridlock on hand-checked workloads: two stations whose machines hold jobs blocked for each other, broken by
scrapping the newest or the least urgent of them, with a fixture held while blocked; a chain that is not a gridlock."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=2 route=A1,B1
    RELEASE at=0 name=bbb prio=8 route=B1,F1,A1
    RELEASE at=0 name=ccc prio=5 route=A1
    RELEASE at=0 name=ddd prio=5 route=B1
"""

# 0: ccc and ddd are blocked behind aaa and bbb. 1: aaa ends at A1 and is blocked for B (ddd is blocked for B), and
# bbb ends at B1, takes fixture 1 and is blocked for A, holding B1. Right before dispatch, ccc and ddd are unblocked
# and fill the queues again. Then A and B are in gridlock: each machine holds a job blocked for the other station,
# which has no room.
START = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 BLOCKED ccc A",
    "0 RELEASE ddd", "0 BLOCKED ddd B", "0 START aaa A1", "0 START bbb B1",
    "1 FINISH aaa A1", "1 BLOCKED aaa B", "1 FINISH bbb B1", "1 TAKE bbb 1", "1 BLOCKED bbb A", "1 UNBLOCKED ccc",
    "1 QUEUE ccc A", "1 UNBLOCKED ddd", "1 QUEUE ddd B",
]


def spec_with(victim):
    return spec_of(stations=(1, 1), urgent="HIGH", features={
        "fixtures": {"counts": [1, 1], "handoff": "FIFO"}, "buffers": {"caps": [1, 1], "order": "FIFO"},
        "gridlock": {"victim": victim}})


def test_gridlock_scraps_the_newest_job():
    # bbb was created after aaa: it is scrapped and returns its fixture; B1 is free, ddd starts on it, and at 2 B has
    # room again, so aaa leaves A1 for B and ccc starts on A1.
    assert run(spec_with("NEWEST"), WORKLOAD) == START + [
        "1 GRIDLOCK bbb", "1 SCRAPPED bbb", "1 RETURN bbb 1", "1 START ddd B1",
        "2 FINISH ddd B1", "2 DONE ddd", "2 UNBLOCKED aaa", "2 QUEUE aaa B", "2 START ccc A1", "2 START aaa B1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 FINISH aaa B1", "3 DONE aaa",
        "END 3", "JOB aaa DONE 3 2 0 1", "JOB bbb SCRAPPED 1 1 0 0", "JOB ccc DONE 3 1 1 1", "JOB ddd DONE 2 1 0 1",
        "MACHINE A1 2 2", "MACHINE B1 3 3", "FIXTURE 1 1 0", "FIXTURE 2 1 0", "BUFFER A 2 0", "BUFFER B 2 0",
    ]


def test_gridlock_scraps_the_least_urgent_job():
    # aaa (2) is less urgent than bbb (8): it is scrapped, ccc starts on A1, and at 2 A has room for bbb, which keeps
    # its fixture until it terminates.
    assert run(spec_with("LEAST"), WORKLOAD) == START + [
        "1 GRIDLOCK aaa", "1 SCRAPPED aaa", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 UNBLOCKED bbb", "2 QUEUE bbb A", "2 START bbb A1", "2 START ddd B1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 RETURN bbb 1", "3 FINISH ddd B1", "3 DONE ddd",
        "END 3", "JOB aaa SCRAPPED 1 1 0 0", "JOB bbb DONE 3 2 0 1", "JOB ccc DONE 2 1 0 1", "JOB ddd DONE 3 1 1 1",
        "MACHINE A1 3 3", "MACHINE B1 2 2", "FIXTURE 1 1 0", "FIXTURE 2 1 0", "BUFFER A 2 0", "BUFFER B 2 0",
    ]


def test_a_chain_to_a_station_that_can_make_room_is_no_gridlock():
    spec = spec_of(stations=(1, 1, 1), features={"buffers": {"caps": [1, 1, 1], "order": "FIFO"},
                                                 "gridlock": {"victim": "NEWEST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=B1,C1
        RELEASE at=0 name=ccc prio=5 route=C3
        RELEASE at=0 name=ddd prio=5 route=C1
        RELEASE at=0 name=eee prio=5 route=B1
    """)
    # 1: aaa holds A1, blocked for B, and bbb holds B1, blocked for C; eee and then ddd, blocked before them, are
    # unblocked in letter order. A and B are all held, but C1 holds ccc, which is not blocked: B leaves the list, and
    # then A. No job is scrapped; the chain clears as C makes room.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc C",
        "0 RELEASE ddd", "0 BLOCKED ddd C", "0 RELEASE eee", "0 BLOCKED eee B", "0 START aaa A1", "0 START bbb B1",
        "0 START ccc C1",
        "1 FINISH aaa A1", "1 BLOCKED aaa B", "1 FINISH bbb B1", "1 BLOCKED bbb C", "1 UNBLOCKED eee",
        "1 QUEUE eee B", "1 UNBLOCKED ddd", "1 QUEUE ddd C",
        "3 FINISH ccc C1", "3 DONE ccc", "3 START ddd C1",
        "4 FINISH ddd C1", "4 DONE ddd", "4 UNBLOCKED bbb", "4 QUEUE bbb C", "4 START eee B1", "4 START bbb C1",
        "5 FINISH eee B1", "5 DONE eee", "5 FINISH bbb C1", "5 DONE bbb", "5 UNBLOCKED aaa", "5 QUEUE aaa B",
        "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 2 0 4", "JOB bbb DONE 5 2 0 3", "JOB ccc DONE 3 3 0 0", "JOB ddd DONE 4 1 2 1",
        "JOB eee DONE 5 1 3 1", "MACHINE A1 1 1", "MACHINE B1 3 3", "MACHINE C1 5 3", "BUFFER A 0 0",
        "BUFFER B 2 0", "BUFFER C 2 0",
    ]


def test_gridlock_smoke_and_witnesses():
    smoke(["gridlock"], n_specs=8, n_workloads=10)
    smoke(["gridlock", "fixtures", "cancel", "setups", "alternates", "transport"], n_specs=8, n_workloads=10, seed=5)
    found = witnessed_changes("gridlock", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("To break a gridlock, the simulator", 0) >= 4, found
