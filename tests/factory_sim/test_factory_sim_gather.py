"""Gather points on hand-checked workloads: a group that completes, the group order, waiters that terminate, groups
that are disbanded when no group can fill any more, and fixtures held while waiting."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def gather(sizes, order="ARRIVAL", leftover="GO"):
    return {"sizes": list(sizes), "order": order, "leftover": leftover}


def test_group_completes_and_goes_on_in_arrival_order():
    spec = spec_of(stations=(1, 1), features={"gather": gather((2, 3))})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,G1,B1
        RELEASE at=0 name=bbb prio=5 route=A2,G1,B1
    """)
    # aaa reaches G1 at 1: counting it, 1 job < size 2, so it waits. bbb reaches G1 at 3 and completes the group:
    # GATHERED bbb 1. In arrival order aaa goes on first (it wakes and enters B), then bbb, without a wakeup.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa GATHER", "1 START bbb A1",
        "3 FINISH bbb A1", "3 GATHERED bbb 1", "3 WAKE aaa", "3 QUEUE aaa B", "3 QUEUE bbb B", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa", "4 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 4 2 0", "JOB bbb DONE 5 3 2", "MACHINE A1 3 2", "MACHINE B1 2 2",
        "GATHER 1 0 1", "GATHER 2 0 0",
    ]


def test_priority_group_order_and_cancelled_waiter():
    spec = spec_of(stations=(1, 1), urgent="LOW",
                   features={"gather": gather((3, 2), order="PRIORITY"), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=7 route=A1,G1,B1
        RELEASE at=0 name=bbb prio=4 route=A1,G1,B1
        RELEASE at=0 name=ccc prio=4 route=A1,G1,B1
        RELEASE at=0 name=ddd prio=2 route=A1,G1,B1
        CANCEL at=2 name=aaa
    """)
    # Size 3. aaa waits at 1 and bbb at 2; aaa is cancelled at 2 and no longer waits, so ccc at 3 is the second
    # waiter, and ddd completes the group at 4. A smaller number is more urgent: ddd (2) goes on first, without a
    # wakeup, then bbb and ccc (both 4) in arrival order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa GATHER", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb GATHER", "2 CANCELLED aaa", "2 START ccc A1",
        "3 FINISH ccc A1", "3 WAIT ccc GATHER", "3 START ddd A1",
        "4 FINISH ddd A1", "4 GATHERED ddd 1", "4 QUEUE ddd B", "4 WAKE bbb", "4 QUEUE bbb B", "4 WAKE ccc",
        "4 QUEUE ccc B", "4 START ddd B1",
        "5 FINISH ddd B1", "5 DONE ddd", "5 START bbb B1",
        "6 FINISH bbb B1", "6 DONE bbb", "6 START ccc B1",
        "7 FINISH ccc B1", "7 DONE ccc",
        "END 7", "JOB aaa CANCELLED 2 1 0", "JOB bbb DONE 6 2 2", "JOB ccc DONE 7 2 4", "JOB ddd DONE 5 2 3",
        "MACHINE A1 4 4", "MACHINE B1 3 3", "GATHER 1 0 1", "GATHER 2 0 0",
    ]


def test_disbanded_groups_go_on_with_transfer():
    spec = spec_of(stations=(1, 1), transfer=1, features={"gather": gather((3, 2), leftover="GO")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,G1,B1
        RELEASE at=0 name=bbb prio=5 route=A2,G2,B1
        RELEASE at=0 name=ccc prio=5 route=A3,G1,A1
    """)
    # aaa waits at G1 (1), bbb at G2 (3), ccc at G1 (6). At the end of the completion step of 6 every command has
    # taken effect and every job waits at a gather point: G1 then G2 disband. aaa and bbb move to B (1 tick); ccc
    # goes back to A, the station of its last operation, and enters at once. At 7 the move waits end in the order in
    # which they began: aaa's, then bbb's.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa GATHER", "1 START bbb A1",
        "3 FINISH bbb A1", "3 WAIT bbb GATHER", "3 START ccc A1",
        "6 FINISH ccc A1", "6 WAIT ccc GATHER", "6 DISBANDED 1", "6 WAKE aaa", "6 WAIT aaa MOVE", "6 WAKE ccc",
        "6 QUEUE ccc A", "6 DISBANDED 2", "6 WAKE bbb", "6 WAIT bbb MOVE", "6 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc", "7 WAKE aaa", "7 QUEUE aaa B", "7 WAKE bbb", "7 QUEUE bbb B",
        "7 START aaa B1",
        "8 FINISH aaa B1", "8 DONE aaa", "8 START bbb B1",
        "9 FINISH bbb B1", "9 DONE bbb",
        "END 9", "JOB aaa DONE 8 2 0", "JOB bbb DONE 9 3 2", "JOB ccc DONE 7 4 3", "MACHINE A1 7 4",
        "MACHINE B1 2 2", "GATHER 1 0 0", "GATHER 2 0 0",
    ]


def test_scrapped_after_the_last_command_returns_its_fixture():
    spec = spec_of(stations=(1,), wake_first=False,
                   features={"fixtures": {"counts": [1, 1], "handoff": "FIFO"},
                             "gather": gather((2, 2), leftover="SCRAP")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,A1,G1,A1
        RELEASE at=5 name=bbb prio=5 route=A1
    """)
    # aaa holds fixture 1 while it waits at G1 from 2. The RELEASE of bbb takes effect at 5, after the completion
    # step, so the first completion step after the last command is that of 6: there aaa is the only job left and it
    # waits at a gather point, so G1 disbands, aaa is scrapped and returns its fixture in its clean-up.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 WAIT aaa GATHER",
        "5 RELEASE bbb", "5 QUEUE bbb A", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb", "6 DISBANDED 1", "6 SCRAPPED aaa", "6 RETURN aaa 1",
        "END 6", "JOB aaa SCRAPPED 6 2 0", "JOB bbb DONE 6 1 0", "MACHINE A1 3 3",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0", "GATHER 1 0 0", "GATHER 2 0 0",
    ]


def test_no_disband_while_a_job_waits_elsewhere():
    spec = spec_of(stations=(1,), features={"fixtures": {"counts": [1, 1], "handoff": "FIFO"},
                                            "gather": gather((2, 2), leftover="SCRAP")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,A1,G1,A1
        RELEASE at=0 name=ccc prio=5 route=A1,F1,A1,G1,A1
    """)
    # aaa takes fixture 1 and keeps it while it waits at G1; ccc waits for that fixture, not at a gather point, so
    # the gather point never disbands and both jobs wait until the horizon.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE ccc", "0 QUEUE ccc A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 WAIT ccc FIXTURE", "2 START aaa A1",
        "3 FINISH aaa A1", "3 WAIT aaa GATHER",
        "END 400", "JOB aaa WAITING - 2 1", "JOB ccc WAITING - 1 1", "MACHINE A1 3 3",
        "FIXTURE 1 0 1", "FIXTURE 2 1 0", "GATHER 1 1 0", "GATHER 2 0 0",
    ]


def test_gather_smoke_and_witnesses():
    smoke(["gather", "stores", "racks", "ovens", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("gather", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert found.get("The jobs of a group", 0) >= 6, found
    assert found.get("The jobs of a disbanded group are", 0) + found.get("The jobs of a disbanded group", 0) >= 6, \
        found
    assert found.get("Gather point 1", 0) + found.get("Gather point 2", 0) >= 6, found
