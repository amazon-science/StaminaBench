"""Defects on hand-checked workloads: the count per machine or per station, the repeat at the head or the tail of the
queue, a defective last operation, a job cancelled as it leaves the machine, a held job and a pinned job."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def defects(every=3, count="MACHINE", queue="TAIL"):
    return {"every": every, "count": count, "queue": queue}


def test_defective_last_operation_is_repeated():
    spec = spec_of(stations=(1,), features={"defects": defects()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,A1
        RELEASE at=0 name=bbb prio=5 route=A2
    """)
    # FINISH events of A1: aaa at 1 (1), bbb at 3 (2), aaa at 4 (3, defective). aaa then repeats its last operation
    # instead of finishing its route: DEFECT, QUEUE, and it starts again at once, ending at 5.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DEFECT aaa A1", "4 QUEUE aaa A", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2 1", "JOB bbb DONE 3 2 1 0", "MACHINE A1 5 4",
    ]


WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A1
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A2,B1
    RELEASE at=0 name=ddd prio=5 route=A1
"""


def test_repeat_at_the_tail_of_the_queue():
    spec = spec_of(stations=(1, 1), features={"defects": defects(queue="TAIL")})
    # The third FINISH of A1, that of ccc at 4, is defective: ccc enters the queue behind ddd, which starts first.
    # ccc repeats its 2 ticks from 5 to 7 and then goes on to B.
    assert run(spec, WORKLOAD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "4 FINISH ccc A1", "4 DEFECT ccc A1", "4 QUEUE ccc A", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd", "5 START ccc A1",
        "7 FINISH ccc A1", "7 QUEUE ccc B", "7 START ccc B1",
        "8 FINISH ccc B1", "8 DONE ccc",
        "END 8", "JOB aaa DONE 1 1 0 0", "JOB bbb DONE 2 1 1 0", "JOB ccc DONE 8 5 3 1", "JOB ddd DONE 5 1 4 0",
        "MACHINE A1 7 5", "MACHINE B1 1 1",
    ]


def test_repeat_at_the_head_of_the_queue():
    spec = spec_of(stations=(1, 1), features={"defects": defects(queue="HEAD")})
    # ccc enters the queue before ddd and starts again at once at 4; ddd starts when ccc moves on to B at 6.
    assert run(spec, WORKLOAD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "4 FINISH ccc A1", "4 DEFECT ccc A1", "4 QUEUE ccc A", "4 START ccc A1",
        "6 FINISH ccc A1", "6 QUEUE ccc B", "6 START ddd A1", "6 START ccc B1",
        "7 FINISH ddd A1", "7 DONE ddd", "7 FINISH ccc B1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 1 1 0 0", "JOB bbb DONE 2 1 1 0", "JOB ccc DONE 7 5 2 1", "JOB ddd DONE 7 1 6 0",
        "MACHINE A1 7 5", "MACHINE B1 1 1",
    ]


def test_count_per_station():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=1 name=ccc prio=5 route=A1
    """
    # FINISH events: aaa on A1 at 1, ccc on A1 at 2, bbb on A2 at 2 (machine order). Per machine no count reaches 3.
    machine = spec_of(stations=(2,), features={"defects": defects(count="MACHINE")})
    assert run(machine, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE ccc", "1 QUEUE ccc A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 FINISH bbb A2", "2 DONE bbb",
        "END 2", "JOB aaa DONE 1 1 0 0", "JOB bbb DONE 2 2 0 0", "JOB ccc DONE 2 1 0 0", "MACHINE A1 2 2",
        "MACHINE A2 2 1",
    ]
    # Per station, the FINISH of bbb is the third one of A: bbb repeats its operation on A1, the first idle machine.
    station = spec_of(stations=(2,), features={"defects": defects(count="STATION")})
    assert run(station, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE ccc", "1 QUEUE ccc A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 FINISH bbb A2", "2 DEFECT bbb A2", "2 QUEUE bbb A", "2 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 1 1 0 0", "JOB bbb DONE 4 4 0 1", "JOB ccc DONE 2 1 0 0", "MACHINE A1 4 3",
        "MACHINE A2 2 1",
    ]


def test_pending_cancel_wins_and_the_finish_counts():
    spec = spec_of(stations=(1,), features={"cancel": {"mode": "AFTER"}, "defects": defects()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A2,A1
        RELEASE at=0 name=ddd prio=5 route=A1
        CANCEL at=3 name=ccc
    """)
    # The FINISH of ccc at 4 is the third of A1, but ccc's cancel is pending: it is cancelled right after its FINISH
    # and writes no DEFECT. The FINISH of ddd at 5 is the fourth, not defective.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "3 CANCEL_PENDING ccc",
        "4 FINISH ccc A1", "4 CANCELLED ccc", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd",
        "END 5", "JOB aaa DONE 1 1 0 0", "JOB bbb DONE 2 1 1 0", "JOB ccc CANCELLED 4 2 2 0",
        "JOB ddd DONE 5 1 4 0", "MACHINE A1 5 4",
    ]


def test_held_job_with_a_defective_operation_enters_the_state_held():
    spec = spec_of(stations=(1,), features={"hold": {"queued": "STAY", "busy": "FINISH", "free_to": "HEAD"},
                                            "defects": defects()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A2,A1
        RELEASE at=0 name=ddd prio=5 route=A1
        HOLD at=3 name=ccc
        FREE at=6 name=ccc
    """)
    # ccc is held on A1 at 3. Its FINISH at 4 is the third of A1: DEFECT, and instead of the queue ccc enters the
    # state HELD (no QUEUE), so ddd starts. Freed at 6, it enters the queue and repeats its 2 ticks. Its FINISH at 8
    # (fifth) lets it go on to its last operation; the FINISH at 9 is the sixth, defective again, so it repeats the
    # last operation too and finishes at 10.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "3 HELD ccc",
        "4 FINISH ccc A1", "4 DEFECT ccc A1", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd",
        "6 FREED ccc", "6 QUEUE ccc A", "6 START ccc A1",
        "8 FINISH ccc A1", "8 QUEUE ccc A", "8 START ccc A1",
        "9 FINISH ccc A1", "9 DEFECT ccc A1", "9 QUEUE ccc A", "9 START ccc A1",
        "10 FINISH ccc A1", "10 DONE ccc",
        "END 10", "JOB aaa DONE 1 1 0 0", "JOB bbb DONE 2 1 1 0", "JOB ccc DONE 10 6 2 2", "JOB ddd DONE 5 1 4 0",
        "MACHINE A1 9 7",
    ]


def test_pinned_job_repeats_on_its_pin_machine():
    spec = spec_of(stations=(2,), features={"pinning": {"missing": "TOP", "mode": "ONLY"},
                                            "defects": defects(count="STATION")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,U2,A1
        RELEASE at=0 name=bbb prio=5 route=A2
    """)
    # aaa is pinned to A2, which bbb holds until 2. The FINISH of aaa at 3 is the third of station A: aaa repeats
    # its pinned operation, again on A2 although A1 is idle and comes first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 PIN aaa 2", "1 QUEUE aaa A",
        "2 FINISH bbb A2", "2 DONE bbb", "2 START aaa A2",
        "3 FINISH aaa A2", "3 DEFECT aaa A2", "3 QUEUE aaa A", "3 START aaa A2",
        "4 FINISH aaa A2", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 3 1 1", "JOB bbb DONE 2 2 0 0", "MACHINE A1 1 1", "MACHINE A2 4 3", "PINS A1 0",
        "PINS A2 2",
    ]


def test_defects_smoke_and_witnesses():
    smoke(["defects"], n_specs=8, n_workloads=10)
    smoke(["defects", "inspection", "promote", "cancel", "maxflow", "hold", "reroute", "outsourcing", "alternates",
           "buffers", "transport", "progress", "trace", "pinning"], n_specs=8, n_workloads=10, seed=3)
    found = witnessed_changes("defects", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("Defective operations are", 0) >= 4, found
    assert found.get("A job that repeats a defective operation", 0) >= 4, found
    assert sum(n for key, n in found.items() if key.startswith("Every")) >= 4, found
