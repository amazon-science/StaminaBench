"""Pallets: taking a pallet before the first move, the pallet queue, returns at once or ticks later in ascending
order, the choice of the free pallet and of the next taker, the JOB field and the report lines, and the meetings with
cadence, the WIP limit, precedence, hold, split and replace, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_pallets_returned_at_once_pass_to_the_first_waiting_job():
    spec = spec_of(stations=(1, 1), features={"pallets": {"count": 2, "pick": "LOWEST", "order": "FIFO", "ret": 0}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=B1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=B1
    """)
    # aaa and bbb take pallets 1 and 2; ccc and ddd wait in the pallet queue. Each return in the clean-up of a DONE
    # passes the pallet to the first waiting job, which wakes and enters the queue of its first station at once.
    # Held times: pallet 1 by aaa in the run steps 0 and 1 and by ddd in 2; pallet 2 by bbb in 0 and ccc in 1 and 2.
    assert out == [
        "0 RELEASE aaa", "0 PALLET aaa 1", "0 QUEUE aaa A", "0 RELEASE bbb", "0 PALLET bbb 2", "0 QUEUE bbb B",
        "0 RELEASE ccc", "0 WAIT ccc PALLET", "0 RELEASE ddd", "0 WAIT ddd PALLET", "0 START aaa A1",
        "0 START bbb B1",
        "1 FINISH bbb B1", "1 DONE bbb", "1 RETURNED 2", "1 PALLET ccc 2", "1 WAKE ccc", "1 QUEUE ccc A",
        "2 FINISH aaa A1", "2 DONE aaa", "2 RETURNED 1", "2 PALLET ddd 1", "2 WAKE ddd", "2 QUEUE ddd B",
        "2 START ccc A1", "2 START ddd B1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 RETURNED 2", "3 FINISH ddd B1", "3 DONE ddd", "3 RETURNED 1",
        "END 3", "JOB aaa DONE 2 2 0 1", "JOB bbb DONE 1 1 0 2", "JOB ccc DONE 3 1 1 2", "JOB ddd DONE 3 1 0 1",
        "MACHINE A1 3 2", "MACHINE B1 2 2", "PALLET 1 2 3", "PALLET 2 2 3",
    ]


def test_late_returns_in_ascending_order_the_most_urgent_taker_and_the_pallet_free_the_longest():
    spec = spec_of(stations=(2,), urgent="HIGH",
                   features={"pallets": {"count": 3, "pick": "LONGEST", "order": "PRIORITY", "ret": 1}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A4
        RELEASE at=0 name=ccc prio=5 route=A4
        RELEASE at=0 name=ddd prio=2 route=A1
        RELEASE at=0 name=eee prio=8 route=A1
        RELEASE at=3 name=fff prio=5 route=A1
        RELEASE at=8 name=ggg prio=5 route=A1
    """)
    # At 0 every pallet counts as free since 0: aaa, bbb and ccc take 1, 2, 3 by number. A pallet is returned at the
    # start of tick f + 1 and passes to the most urgent waiting job: pallet 1 at 2 to eee (8) before ddd (2), pallet
    # 2 at 5 to fff (5) before ddd. At 5 ccc (pallet 3) and eee (pallet 1) terminate; at 6 both are returned in
    # ascending order, so ddd gets pallet 1 and pallet 3 becomes free at 6. Pallet 2 is free from 7 and pallet 1 from
    # 8, so ggg takes pallet 3, free the longest. The simulation ends at 9 with pallet 3 in return.
    assert out == [
        "0 RELEASE aaa", "0 PALLET aaa 1", "0 QUEUE aaa A", "0 RELEASE bbb", "0 PALLET bbb 2", "0 QUEUE bbb A",
        "0 RELEASE ccc", "0 PALLET ccc 3", "0 QUEUE ccc A", "0 RELEASE ddd", "0 WAIT ddd PALLET", "0 RELEASE eee",
        "0 WAIT eee PALLET", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START ccc A1",
        "2 RETURNED 1", "2 PALLET eee 1", "2 WAKE eee", "2 QUEUE eee A",
        "3 RELEASE fff", "3 WAIT fff PALLET",
        "4 FINISH bbb A2", "4 DONE bbb", "4 START eee A2",
        "5 RETURNED 2", "5 PALLET fff 2", "5 WAKE fff", "5 QUEUE fff A", "5 FINISH ccc A1", "5 DONE ccc",
        "5 FINISH eee A2", "5 DONE eee", "5 START fff A1",
        "6 RETURNED 1", "6 PALLET ddd 1", "6 WAKE ddd", "6 QUEUE ddd A", "6 RETURNED 3", "6 FINISH fff A1",
        "6 DONE fff", "6 START ddd A1",
        "7 RETURNED 2", "7 FINISH ddd A1", "7 DONE ddd",
        "8 RETURNED 1", "8 RELEASE ggg", "8 PALLET ggg 3", "8 QUEUE ggg A", "8 START ggg A1",
        "9 FINISH ggg A1", "9 DONE ggg",
        "END 9", "JOB aaa DONE 1 1 0 1", "JOB bbb DONE 4 4 0 2", "JOB ccc DONE 5 4 1 3", "JOB ddd DONE 7 1 0 1",
        "JOB eee DONE 5 1 2 1", "JOB fff DONE 6 1 0 2", "JOB ggg DONE 9 1 0 3",
        "MACHINE A1 8 5", "MACHINE A2 5 2", "PALLET 1 3 5", "PALLET 2 2 5", "PALLET 3 2 6",
    ]


def test_the_pallets_come_after_cadence_the_wip_limit_and_precedence():
    spec = spec_of(stations=(1,), features={
        "cadence": {"period": 2, "pick": "FIFO", "point": "COMMANDS"},
        "conwip": {"limit": 3, "pick": "FIFO", "free": "END"},
        "precedence": {"ends": "ANY", "order": "FIFO"},
        "pallets": {"count": 2, "pick": "LOWEST", "order": "FIFO", "ret": 0}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=1 name=bbb prio=5 route=A1 after=ccc
        RELEASE at=1 name=ccc prio=5 route=A1
        RELEASE at=2 name=ddd prio=5 route=A1
        RELEASE at=2 name=eee prio=5 route=A1
    """)
    # At 2 aaa's pallet 1 comes back in its clean-up, so ddd and eee, released at a multiple of 2, take 1 and 2.
    # Right after the commands, bbb is launched, enters the factory (3 of 3) and waits for ccc, without a pallet; ccc
    # is waitlisted. At 3 the clean-up of ddd admits ccc (WIP limit) before ddd's pallet comes back: ccc waits for a
    # pallet and takes pallet 1 when it is returned. At 5 bbb wakes in ccc's clean-up before ccc's pallet comes back
    # and takes pallet 2, free since 4.
    assert out == [
        "0 RELEASE aaa", "0 PALLET aaa 1", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 DEFER bbb 2", "1 RELEASE ccc", "1 DEFER ccc 2",
        "2 FINISH aaa A1", "2 DONE aaa", "2 RETURNED 1", "2 RELEASE ddd", "2 PALLET ddd 1", "2 QUEUE ddd A",
        "2 RELEASE eee", "2 PALLET eee 2", "2 QUEUE eee A", "2 LAUNCH bbb", "2 WAIT bbb AFTER", "2 LAUNCH ccc",
        "2 WAITLIST ccc", "2 START ddd A1",
        "3 FINISH ddd A1", "3 DONE ddd", "3 ADMIT ccc", "3 WAIT ccc PALLET", "3 RETURNED 1", "3 PALLET ccc 1",
        "3 WAKE ccc", "3 QUEUE ccc A", "3 START eee A1",
        "4 FINISH eee A1", "4 DONE eee", "4 RETURNED 2", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc", "5 WAKE bbb", "5 PALLET bbb 2", "5 QUEUE bbb A", "5 RETURNED 1",
        "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb", "6 RETURNED 2",
        "END 6", "JOB aaa DONE 2 2 0 0 1", "JOB bbb DONE 6 1 0 3 2", "JOB ccc DONE 5 1 1 0 1",
        "JOB ddd DONE 3 1 0 0 1", "JOB eee DONE 4 1 1 0 2", "MACHINE A1 6 5", "PALLET 1 3 5", "PALLET 2 2 3",
    ]


def test_a_held_waiter_takes_the_pallet_when_freed_and_lots_and_replacements_need_none():
    spec = spec_of(stations=(1,), features={
        "split": {"queue": "TAIL", "prio": "SAME", "first": "CHILDREN"},
        "replace": {"route": "WHOLE", "queue": "TAIL"}, "cancel": {"mode": "NOW"},
        "hold": {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"},
        "precedence": {"ends": "ANY", "order": "FIFO"},
        "pallets": {"count": 2, "pick": "LONGEST", "order": "FIFO", "ret": 1}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,A1
        RELEASE at=0 name=bbb prio=5 route=A1 after=aaa
        HOLD at=1 name=bbb
        CANCEL at=1 name=aaa.1
        FREE at=5 name=bbb
    """)
    # aaa takes pallet 1; its child aaa.1 and the replacement aaa.1r take none. bbb waits for aaa and is held at 1.
    # At 1 aaa splits after its FINISH (the child goes on first), then aaa.1 is cancelled and replaced. At 2 aaa is
    # DONE: bbb's wait ends while it is held (no WAKE, state HELD), and pallet 1 is in return until 3. At 5 FREED bbb
    # goes on with its route and reaches the pallets: pallet 2 is free since 0 and pallet 1 since 3, so it takes 2.
    assert out == [
        "0 RELEASE aaa", "0 PALLET aaa 1", "0 QUEUE aaa A", "0 RELEASE bbb", "0 WAIT bbb AFTER",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 A", "1 QUEUE aaa A", "1 HELD bbb",
        "1 CANCELLED aaa.1", "1 REPLACE aaa.1 aaa.1r", "1 QUEUE aaa.1r A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START aaa.1r A1",
        "3 RETURNED 1", "3 FINISH aaa.1r A1", "3 DONE aaa.1r",
        "5 FREED bbb", "5 PALLET bbb 2", "5 QUEUE bbb A", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 2 2 0 0 1", "JOB bbb DONE 6 1 0 2 2", "JOB aaa.1 CANCELLED 1 0 0 0 -",
        "JOB aaa.1r DONE 3 1 1 0 -", "MACHINE A1 4 4", "PALLET 1 1 2", "PALLET 2 1 1",
    ]


def test_pallets_smoke_and_witnesses():
    smoke(["pallets", "precedence", "cadence", "conwip", "hold", "cancel", "maxflow", "replace", "split", "join",
           "buffers", "stores", "gather"], n_specs=12, n_workloads=12, seed=3)
    found = witnessed_changes("pallets", n_specs=10)
    assert found.get("add", 0) >= 8, found
    for prefix in ("The factory", "A returned pallet", "A pallet is"):
        assert sum(v for k, v in found.items() if k.startswith(prefix)) >= 7, (prefix, found)
    assert found.get("A job", 0) >= 4, found
