"""Precedence: the precedence check of the key `after` (a name that no job has, a predecessor that has terminated or
not), the order in which the waiting jobs go on, the cancels of the `DONE` mode with their chains, and the meetings
with cancel, replace, hold, cadence, the WIP limit and pallets, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

BASIC = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=B1 after=aaa
    RELEASE at=0 name=ccc prio=7 route=A1 after=aaa
    RELEASE at=0 name=ddd prio=5 route=B1 after=zzz
    RELEASE at=1 name=eee prio=5 route=B1 after=ddd
"""
BASIC_HEAD = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 WAIT bbb AFTER", "0 RELEASE ccc", "0 WAIT ccc AFTER",
    "0 RELEASE ddd", "0 QUEUE ddd B", "0 START aaa A1", "0 START ddd B1",
    "1 FINISH ddd B1", "1 DONE ddd", "1 RELEASE eee", "1 QUEUE eee B", "1 START eee B1",
]
BASIC_TAIL = [
    "2 START ccc A1", "2 START bbb B1",
    "3 FINISH ccc A1", "3 DONE ccc", "3 FINISH bbb B1", "3 DONE bbb",
    "END 3", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 3 1 0 2", "JOB ccc DONE 3 1 0 2", "JOB ddd DONE 1 1 0 0",
    "JOB eee DONE 2 1 0 0", "MACHINE A1 3 2", "MACHINE B1 3 3",
]


def test_the_check_and_the_order_of_the_waiting_jobs():
    # At 0 aaa exists and has not terminated when bbb and ccc reach the check: both wait. No job is named zzz, so
    # ddd moves at once. At 1 ddd has terminated (DONE in the completion step), so eee moves at once. At 2 aaa ends
    # in the completion step and its waiting jobs go on in its clean-up, each moving to its station at once: in the
    # order in which they began to wait (bbb, ccc), or with PRIORITY the most urgent first (ccc, prio 7, larger is
    # more urgent). eee left B1 in the same completion step, after aaa (machine order), so B1 is idle for bbb. Both
    # waited in the run steps of 0 and 1: after time 2.
    out = run(spec_of(stations=(1, 1), features={"precedence": {"ends": "ANY", "order": "FIFO"}}), BASIC)
    assert out == BASIC_HEAD + [
        "2 FINISH aaa A1", "2 DONE aaa", "2 WAKE bbb", "2 QUEUE bbb B", "2 WAKE ccc", "2 QUEUE ccc A",
        "2 FINISH eee B1", "2 DONE eee"] + BASIC_TAIL
    out = run(spec_of(stations=(1, 1), features={"precedence": {"ends": "ANY", "order": "PRIORITY"}}), BASIC)
    assert out == BASIC_HEAD + [
        "2 FINISH aaa A1", "2 DONE aaa", "2 WAKE ccc", "2 QUEUE ccc A", "2 WAKE bbb", "2 QUEUE bbb B",
        "2 FINISH eee B1", "2 DONE eee"] + BASIC_TAIL


CHAIN = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=0 name=bbb prio=5 route=A1 after=aaa
    RELEASE at=0 name=ccc prio=5 route=A1 after=bbb
    CANCEL at=1 name=aaa
    RELEASE at=2 name=ddd prio=5 route=A1 after=aaa
    RELEASE at=2 name=eee prio=5 route=A1 after=fff
"""


def test_a_cancelled_predecessor_in_either_mode():
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 WAIT bbb AFTER", "0 RELEASE ccc",
            "0 WAIT ccc AFTER", "0 START aaa A1", "1 CANCELLED aaa"]
    # ANY: the cancel of aaa ends the wait of bbb, which starts at 1; ccc waits for bbb until bbb is DONE at 2. At 2
    # ddd finds aaa terminated and eee finds no job named fff: both move at once, behind ccc.
    out = run(spec_of(stations=(1,), features={"cancel": {"mode": "NOW"},
                                               "precedence": {"ends": "ANY", "order": "FIFO"}}), CHAIN)
    assert out == head + [
        "1 WAKE bbb", "1 QUEUE bbb A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 WAKE ccc", "2 QUEUE ccc A", "2 RELEASE ddd", "2 QUEUE ddd A",
        "2 RELEASE eee", "2 QUEUE eee A", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START ddd A1",
        "4 FINISH ddd A1", "4 DONE ddd", "4 START eee A1",
        "5 FINISH eee A1", "5 DONE eee",
        "END 5", "JOB aaa CANCELLED 1 1 0 0", "JOB bbb DONE 2 1 0 1", "JOB ccc DONE 3 1 0 2",
        "JOB ddd DONE 4 1 1 0", "JOB eee DONE 5 1 2 0", "MACHINE A1 5 5",
    ]
    # DONE: aaa terminated CANCELLED, so bbb is cancelled in its clean-up, and in bbb's clean-up ccc, which waits for
    # bbb. At 2 ddd finds aaa terminated in another state than DONE: it is cancelled at once, without moving.
    out = run(spec_of(stations=(1,), features={"cancel": {"mode": "NOW"},
                                               "precedence": {"ends": "DONE", "order": "FIFO"}}), CHAIN)
    assert out == head + [
        "1 CANCELLED bbb", "1 CANCELLED ccc",
        "2 RELEASE ddd", "2 CANCELLED ddd", "2 RELEASE eee", "2 QUEUE eee A", "2 START eee A1",
        "3 FINISH eee A1", "3 DONE eee",
        "END 3", "JOB aaa CANCELLED 1 1 0 0", "JOB bbb CANCELLED 1 0 0 1", "JOB ccc CANCELLED 1 0 0 1",
        "JOB ddd CANCELLED 2 0 0 0", "JOB eee DONE 3 1 0 0", "MACHINE A1 2 2",
    ]


def test_cancelled_waiters_are_replaced_and_their_replacements_have_no_predecessor():
    spec = spec_of(stations=(1,), features={
        "replace": {"route": "WHOLE", "queue": "TAIL"}, "cancel": {"mode": "NOW"},
        "precedence": {"ends": "DONE", "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1 after=aaa
        CANCEL at=1 name=aaa
    """)
    # In the clean-up of aaa, its replacement comes before the jobs that wait for it (Termination): aaar enters A.
    # Then bbb is cancelled, and in its own clean-up it is replaced by bbbr, which has no predecessor and enters A
    # at once.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 WAIT bbb AFTER", "0 START aaa A1",
        "1 CANCELLED aaa", "1 REPLACE aaa aaar", "1 QUEUE aaar A", "1 CANCELLED bbb", "1 REPLACE bbb bbbr",
        "1 QUEUE bbbr A", "1 START aaar A1",
        "4 FINISH aaar A1", "4 DONE aaar", "4 START bbbr A1",
        "5 FINISH bbbr A1", "5 DONE bbbr",
        "END 5", "JOB aaa CANCELLED 1 1 0 0", "JOB bbb CANCELLED 1 0 0 1", "JOB aaar DONE 4 3 0 0",
        "JOB bbbr DONE 5 1 3 0", "MACHINE A1 5 3",
    ]


def test_a_held_waiter_and_the_check_after_cadence_and_the_wip_limit():
    spec = spec_of(stations=(1,), features={
        "hold": {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"},
        "cadence": {"period": 2, "pick": "FIFO", "point": "COMMANDS"},
        "conwip": {"limit": 3, "pick": "FIFO", "free": "END"},
        "precedence": {"ends": "ANY", "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=1 name=bbb prio=5 route=A1 after=ccc
        RELEASE at=1 name=ccc prio=5 route=A1 after=aaa
        RELEASE at=1 name=ddd prio=5 route=A1
        HOLD at=2 name=ccc
        FREE at=5 name=ccc
    """)
    # bbb, ccc and ddd are deferred at 1 and launched at 2 right after the commands, in which ccc was held while
    # deferred. Each reaches the check after its LAUNCH and the WIP limit: bbb enters the factory (2 of 3) and waits
    # for ccc, which exists (it was created at 1, after bbb) and has not terminated; ccc enters (3 of 3) and waits for
    # aaa, as being held does not change the rules; ddd is waitlisted. At 3 aaa is DONE: in its clean-up the WIP limit
    # admits ddd first (Termination), then ccc's wait ends while it is held: no WAKE, it enters the state HELD. At 5
    # FREED ccc: it goes on with its route and enters A. At 6 ccc is DONE and bbb wakes. After times: bbb waited in
    # the run steps 2 to 5, ccc in that of 2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 DEFER bbb 2", "1 RELEASE ccc", "1 DEFER ccc 2", "1 RELEASE ddd", "1 DEFER ddd 2",
        "2 HELD ccc", "2 LAUNCH bbb", "2 WAIT bbb AFTER", "2 LAUNCH ccc", "2 WAIT ccc AFTER", "2 LAUNCH ddd",
        "2 WAITLIST ddd",
        "3 FINISH aaa A1", "3 DONE aaa", "3 ADMIT ddd", "3 QUEUE ddd A", "3 START ddd A1",
        "4 FINISH ddd A1", "4 DONE ddd",
        "5 FREED ccc", "5 QUEUE ccc A", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc", "6 WAKE bbb", "6 QUEUE bbb A", "6 START bbb A1",
        "7 FINISH bbb A1", "7 DONE bbb",
        "END 7", "JOB aaa DONE 3 3 0 0", "JOB bbb DONE 7 1 0 4", "JOB ccc DONE 6 1 0 1", "JOB ddd DONE 4 1 0 0",
        "MACHINE A1 6 4",
    ]


def test_a_waiter_that_wakes_waits_for_a_pallet_returned_later_in_the_same_clean_up():
    spec = spec_of(stations=(1,), features={
        "precedence": {"ends": "ANY", "order": "FIFO"},
        "pallets": {"count": 2, "pick": "LOWEST", "order": "FIFO", "ret": 0}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1 after=aaa
    """)
    # ccc waits for aaa before it reaches the pallets, so it takes none at 0. At 2 the clean-up of aaa handles its
    # waiting jobs before its pallet: ccc wakes and finds no free pallet (aaa's pallet 1 is not returned yet, bbb
    # holds 2), so it waits for one; then pallet 1 is returned and passes to ccc at once, whose wait ends again.
    assert out == [
        "0 RELEASE aaa", "0 PALLET aaa 1", "0 QUEUE aaa A", "0 RELEASE bbb", "0 PALLET bbb 2", "0 QUEUE bbb A",
        "0 RELEASE ccc", "0 WAIT ccc AFTER", "0 START aaa A1",
        "2 FINISH aaa A1", "2 DONE aaa", "2 WAKE ccc", "2 WAIT ccc PALLET", "2 RETURNED 1", "2 PALLET ccc 1",
        "2 WAKE ccc", "2 QUEUE ccc A", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 RETURNED 2", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 RETURNED 1",
        "END 4", "JOB aaa DONE 2 2 0 0 1", "JOB bbb DONE 3 1 2 0 2", "JOB ccc DONE 4 1 1 2 1", "MACHINE A1 4 3",
        "PALLET 1 2 4", "PALLET 2 1 3",
    ]


def test_precedence_smoke_and_witnesses():
    smoke(["precedence", "pallets", "cadence", "conwip", "hold", "cancel", "maxflow", "replace", "split", "join",
           "orphans", "fixinherit", "reroute", "buffers"], n_specs=12, n_workloads=12, seed=2)
    found = witnessed_changes("precedence", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("When a predecessor terminates, the jobs that wait for it", 0) >= 7, found
