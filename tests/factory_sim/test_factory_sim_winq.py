"""The rules WINQ and NINQ on hand-checked workloads: the work and the number of the jobs in the next queue, with or
without the jobs on the machines of the next station, the job itself left out of its own station, a job without a
next operation as an empty queue, and the next queues computed anew in every repetition of the dispatch step."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def winq(rule, count, stations=(1, 1, 1), ties="QUEUE"):
    return spec_of(stations=stations, rule=rule, ties=ties, features={"winq": {"count": count}})


def test_work_and_number_in_next_queue():
    workload = """
        RELEASE at=0 name=bxa prio=5 route=B6
        RELEASE at=0 name=bxb prio=5 route=B4
        RELEASE at=0 name=cxa prio=5 route=C6
        RELEASE at=0 name=cxb prio=5 route=C1
        RELEASE at=0 name=cxc prio=5 route=C1
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=ccc prio=5 route=A1,C1
    """
    head = ["0 RELEASE bxa", "0 QUEUE bxa B", "0 RELEASE bxb", "0 QUEUE bxb B", "0 RELEASE cxa", "0 QUEUE cxa C",
            "0 RELEASE cxb", "0 QUEUE cxb C", "0 RELEASE cxc", "0 QUEUE cxc C", "0 RELEASE aaa", "0 QUEUE aaa A",
            "0 RELEASE ccc", "0 QUEUE ccc A"]
    tail = ["6 FINISH bxa B1", "6 DONE bxa", "6 FINISH cxa C1", "6 DONE cxa", "6 START bxb B1", "6 START cxb C1",
            "7 FINISH cxb C1", "7 DONE cxb", "7 START cxc C1", "8 FINISH cxc C1", "8 DONE cxc", "8 START ccc C1",
            "9 FINISH ccc C1", "9 DONE ccc", "10 FINISH bxb B1", "10 DONE bxb", "10 START aaa B1",
            "11 FINISH aaa B1", "11 DONE aaa", "END 11"]
    # Station A is served first at tick 0, so the queues of B and C still hold all their jobs: aaa has the next queue
    # bxa, bxb (work 6 + 4 = 10, number 2) and ccc the next queue cxa, cxb, cxc (work 6 + 1 + 1 = 8, number 3). WINQ
    # starts ccc first, NINQ aaa. The jobs of B and C have no next operation: they rank equal and keep queue order.
    assert run(winq("WINQ", "QUEUE"), workload) == head + [
        "0 START ccc A1", "0 START bxa B1", "0 START cxa C1",
        "1 FINISH ccc A1", "1 QUEUE ccc C", "1 START aaa A1", "2 FINISH aaa A1", "2 QUEUE aaa B"] + tail + [
        "JOB bxa DONE 6 6 0", "JOB bxb DONE 10 4 6", "JOB cxa DONE 6 6 0", "JOB cxb DONE 7 1 6",
        "JOB cxc DONE 8 1 7", "JOB aaa DONE 11 2 9", "JOB ccc DONE 9 2 7",
        "MACHINE A1 2 2", "MACHINE B1 11 3", "MACHINE C1 9 4",
    ]
    assert run(winq("NINQ", "QUEUE"), workload) == head + [
        "0 START aaa A1", "0 START bxa B1", "0 START cxa C1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 START ccc A1", "2 FINISH ccc A1", "2 QUEUE ccc C"] + tail + [
        "JOB bxa DONE 6 6 0", "JOB bxb DONE 10 4 6", "JOB cxa DONE 6 6 0", "JOB cxb DONE 7 1 6",
        "JOB cxc DONE 8 1 7", "JOB aaa DONE 11 2 9", "JOB ccc DONE 9 2 7",
        "MACHINE A1 2 2", "MACHINE B1 11 3", "MACHINE C1 9 4",
    ]


def test_jobs_on_machines_count_by_the_parameter():
    workload = """
        RELEASE at=0 name=xxx prio=5 route=B5
        RELEASE at=1 name=aaa prio=5 route=A2
        RELEASE at=1 name=bbb prio=5 route=A1,B1
        RELEASE at=1 name=ccc prio=5 route=A1,A3
    """
    head = ["0 RELEASE xxx", "0 QUEUE xxx B", "0 START xxx B1",
            "1 RELEASE aaa", "1 QUEUE aaa A", "1 RELEASE bbb", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A",
            "1 START aaa A1", "3 FINISH aaa A1", "3 DONE aaa"]
    # At 1, aaa has no next operation (work 0) and starts first in both cases; ccc, whose next operation is at A,
    # counts aaa and bbb but not itself (2 + 1 = 3). With QUEUE, bbb's next queue at B is empty (0); with STATION it
    # holds xxx on B1 with 4 ticks left (4). Either way aaa comes first.
    # At 3, QUEUE: bbb 0, ccc 1 (bbb's tick): bbb starts. Then ccc goes on at 4 and comes back at 5 for A3.
    assert run(winq("WINQ", "QUEUE", stations=(1, 1)), workload) == head + [
        "3 START bbb A1", "4 FINISH bbb A1", "4 QUEUE bbb B", "4 START ccc A1",
        "5 FINISH ccc A1", "5 QUEUE ccc A", "5 FINISH xxx B1", "5 DONE xxx", "5 START ccc A1", "5 START bbb B1",
        "6 FINISH bbb B1", "6 DONE bbb", "8 FINISH ccc A1", "8 DONE ccc",
        "END 8", "JOB xxx DONE 5 5 0", "JOB aaa DONE 3 2 0", "JOB bbb DONE 6 2 3", "JOB ccc DONE 8 4 3",
        "MACHINE A1 7 4", "MACHINE B1 6 2",
    ]
    # At 3, STATION: bbb counts xxx on B1 with 2 ticks left (2), ccc counts bbb (1) and nobody on the idle A1: ccc
    # starts. At 4 ccc is back for A3, its last operation (work 0), while bbb counts xxx with 1 tick left: ccc again.
    assert run(winq("WINQ", "STATION", stations=(1, 1)), workload) == head + [
        "3 START ccc A1", "4 FINISH ccc A1", "4 QUEUE ccc A", "4 START ccc A1",
        "5 FINISH xxx B1", "5 DONE xxx", "7 FINISH ccc A1", "7 DONE ccc", "7 START bbb A1",
        "8 FINISH bbb A1", "8 QUEUE bbb B", "8 START bbb B1", "9 FINISH bbb B1", "9 DONE bbb",
        "END 9", "JOB xxx DONE 5 5 0", "JOB aaa DONE 3 2 0", "JOB bbb DONE 9 2 6", "JOB ccc DONE 7 4 2",
        "MACHINE A1 7 4", "MACHINE B1 6 2",
    ]


def test_next_queues_computed_anew_in_the_dispatch_step():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=0 name=ccc prio=5 route=A1,B1
        RELEASE at=0 name=xbx prio=5 route=B2
    """
    # NINQ at 0: aaa counts bbb and ccc in its own queue (2), bbb and ccc count xbx at B (1): bbb starts on A1. In the
    # next repetition aaa counts only ccc (1), as ccc does: they rank equal and keep queue order, so aaa starts on A2.
    # At 1, aaa is back for its last operation (0) and comes before ccc (bbb is now in the queue of B: 1).
    assert run(winq("NINQ", "QUEUE", stations=(2, 1)), workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE xbx", "0 QUEUE xbx B", "0 START bbb A1", "0 START aaa A2", "0 START xbx B1",
        "1 FINISH bbb A1", "1 QUEUE bbb B", "1 FINISH aaa A2", "1 QUEUE aaa A", "1 START aaa A1", "1 START ccc A2",
        "2 FINISH aaa A1", "2 DONE aaa", "2 FINISH ccc A2", "2 QUEUE ccc B", "2 FINISH xbx B1", "2 DONE xbx",
        "2 START bbb B1", "3 FINISH bbb B1", "3 DONE bbb", "3 START ccc B1", "4 FINISH ccc B1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 2 1", "JOB ccc DONE 4 2 2", "JOB xbx DONE 2 2 0",
        "MACHINE A1 2 2", "MACHINE A2 2 2", "MACHINE B1 4 3",
    ]


def test_winq_smoke_and_witnesses():
    smoke(["winq"], n_specs=10, n_workloads=10)
    smoke(["winq", "lifo", "swap", "hold", "buffers", "alternates", "inspection", "reroute", "setups", "breakdowns",
           "transport", "lotsize"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("winq", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 5, found
