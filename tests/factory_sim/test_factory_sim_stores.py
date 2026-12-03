"""Stores on hand-checked workloads: puts, takes, hand-overs to waiting takers and putters, the order of the wait
queues, the component a take gets, termination and the report."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def stores(capacities, stocks, order="FIFO", pick="OLDEST"):
    return {"capacities": list(capacities), "stocks": list(stocks), "order": order, "pick": pick}


def test_put_hands_the_component_to_a_waiting_taker():
    spec = spec_of(stations=(1, 1), features={"stores": stores((1, 2), (0, 1))})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,N1,B1
        RELEASE at=0 name=bbb prio=5 route=A2,O1,B1
    """)
    # Store 1 is empty at tick 0, so aaa waits as a taker when it reaches N1 at 1. bbb reaches O1 at 3: store 1 has a
    # taker, so the component goes to aaa at once (PUT, then GOT with bbb as maker), aaa wakes and moves to B, and
    # only then bbb goes on. Store 2 keeps its component of tick 0.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa EMPTY", "1 START bbb A1",
        "3 FINISH bbb A1", "3 PUT bbb 1", "3 GOT aaa 1 bbb", "3 WAKE aaa", "3 QUEUE aaa B", "3 QUEUE bbb B",
        "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa", "4 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 4 2 0", "JOB bbb DONE 5 3 2", "MACHINE A1 3 2", "MACHINE B1 2 2",
        "STORE 1 0 0 0", "STORE 2 1 0 0",
    ]


def test_take_lets_the_most_urgent_putter_put_and_newest_component():
    spec = spec_of(stations=(1, 1), urgent="HIGH",
                   features={"stores": stores((2, 1), (1, 0), order="PRIORITY", pick="NEWEST")})
    out = run(spec, """
        RELEASE at=0 name=pon prio=5 route=A1,O1,B1
        RELEASE at=0 name=ptw prio=2 route=A1,O1,B1
        RELEASE at=0 name=pth prio=8 route=A1,O1,B1
        RELEASE at=0 name=ton prio=5 route=A1,N1,B1
        RELEASE at=0 name=ttw prio=5 route=A1,N1,B1
    """)
    # A1 serves the jobs one per tick in release order. pon fills store 1 (the component of tick 0, then pon's). ptw
    # and pth wait as putters. ton takes the newest component, pon's; then the most urgent putter, pth (8 before 2),
    # puts and wakes before ton goes on. ttw takes the newest again, pth's, and lets ptw put. Store 1 ends full with
    # the component of tick 0 and ptw's.
    assert out == [
        "0 RELEASE pon", "0 QUEUE pon A", "0 RELEASE ptw", "0 QUEUE ptw A", "0 RELEASE pth", "0 QUEUE pth A",
        "0 RELEASE ton", "0 QUEUE ton A", "0 RELEASE ttw", "0 QUEUE ttw A", "0 START pon A1",
        "1 FINISH pon A1", "1 PUT pon 1", "1 QUEUE pon B", "1 START ptw A1", "1 START pon B1",
        "2 FINISH ptw A1", "2 WAIT ptw FULL", "2 FINISH pon B1", "2 DONE pon", "2 START pth A1",
        "3 FINISH pth A1", "3 WAIT pth FULL", "3 START ton A1",
        "4 FINISH ton A1", "4 GOT ton 1 pon", "4 PUT pth 1", "4 WAKE pth", "4 QUEUE pth B", "4 QUEUE ton B",
        "4 START ttw A1", "4 START pth B1",
        "5 FINISH ttw A1", "5 GOT ttw 1 pth", "5 PUT ptw 1", "5 WAKE ptw", "5 QUEUE ptw B", "5 QUEUE ttw B",
        "5 FINISH pth B1", "5 DONE pth", "5 START ton B1",
        "6 FINISH ton B1", "6 DONE ton", "6 START ptw B1",
        "7 FINISH ptw B1", "7 DONE ptw", "7 START ttw B1",
        "8 FINISH ttw B1", "8 DONE ttw",
        "END 8", "JOB pon DONE 2 2 0", "JOB ptw DONE 7 2 2", "JOB pth DONE 5 2 2", "JOB ton DONE 6 2 4",
        "JOB ttw DONE 8 2 6", "MACHINE A1 5 5", "MACHINE B1 5 5", "STORE 1 2 0 0", "STORE 2 0 0 0",
    ]


def test_terminated_waiters_leave_and_urgent_taker_first():
    spec = spec_of(stations=(1, 1), urgent="LOW",
                   features={"stores": stores((1, 1), (0, 1), order="PRIORITY"), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=6 route=A1,N1,B1
        RELEASE at=0 name=bbb prio=3 route=A1,N1,B1
        RELEASE at=0 name=ccc prio=1 route=A1,O2,B1
        RELEASE at=0 name=ddd prio=5 route=A3,O1,B1
        CANCEL at=4 name=ccc
        CANCEL at=7 name=aaa
    """)
    # aaa and bbb wait as takers of the empty store 1; ccc waits as a putter of the full store 2 and is cancelled at
    # 4: it leaves the putters and its component is not put, so store 2 still holds 1. ddd puts into store 1 at 6:
    # a smaller number is more urgent, so bbb (3) gets the component before aaa (6). aaa is still a taker when it is
    # cancelled at 7, after bbb's FINISH in the completion step.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa EMPTY", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb EMPTY", "2 START ccc A1",
        "3 FINISH ccc A1", "3 WAIT ccc FULL", "3 START ddd A1",
        "4 CANCELLED ccc",
        "6 FINISH ddd A1", "6 PUT ddd 1", "6 GOT bbb 1 ddd", "6 WAKE bbb", "6 QUEUE bbb B", "6 QUEUE ddd B",
        "6 START bbb B1",
        "7 FINISH bbb B1", "7 DONE bbb", "7 CANCELLED aaa", "7 START ddd B1",
        "8 FINISH ddd B1", "8 DONE ddd",
        "END 8", "JOB aaa CANCELLED 7 1 0", "JOB bbb DONE 7 2 1", "JOB ccc CANCELLED 4 1 2", "JOB ddd DONE 8 4 4",
        "MACHINE A1 6 4", "MACHINE B1 2 2", "STORE 1 0 0 0", "STORE 2 1 0 0",
    ]


def test_waiters_left_at_the_end_are_reported():
    spec = spec_of(stations=(1,), features={"stores": stores((1, 1), (1, 0))})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,O1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,N2,A1
    """)
    # Store 1 is full and store 2 empty from tick 0, and nothing ever changes them: aaa waits as a putter and bbb as
    # a taker until the horizon.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa FULL", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb EMPTY",
        "END 400", "JOB aaa WAITING - 1 0", "JOB bbb WAITING - 1 1", "MACHINE A1 2 2",
        "STORE 1 1 1 0", "STORE 2 0 0 1",
    ]


def test_stores_smoke_and_witnesses():
    smoke(["stores", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("stores", n_specs=10)
    assert found.get("add", 0) >= 9, found
    for key in ("The next job of a wait queue of a store is", "A job that takes a component from a store"):
        assert found.get(key, 0) >= 5, (key, found)
    assert found.get("Store 1", 0) + found.get("Store 2", 0) >= 10, found
