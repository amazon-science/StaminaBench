"""Timeline: the STATUS events and the TIMELINE line, derived by hand from the text of the section Timeline."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def statuses(out):
    return [line for line in out if " STATUS " in line or line.startswith("TIMELINE ")]


WORKLOAD = """
    RECEIVE at=0 item=bolt qty=5
    ORDER at=0 name=aaa prio=1 lines=bolt:2
    ORDER at=1 name=bbb prio=1 lines=bolt:4
    HOLD at=5 name=bbb
    END at=13
"""


def test_status_at_every_status_tick_with_free_units():
    # T1 (aaa, 2) is picked from 0 to 2, and aaa ships at 2. bbb takes the last 3 free bolts at 1 (T2, picked from 2
    # to 4) and needs 1 more. Status at 0: aaa open, need 0, no waiting task, P1 busy, 5 - 2 = 3 free. At 3: bbb
    # open with need 1, P1 busy, 0 free. At 6, 9 and 12, bbb is HELD (since 5): no open order, no need, P1 idle, 0
    # free, written every time with ALL.
    spec = spec_of(pickers=1, pick_ticks=2, features={"holds": {"tasks": "KEEP"},
                                                      "timeline": {"every": 3, "stock": "FREE", "repeat": "ALL"}})
    assert statuses(run(spec, WORKLOAD)) == [
        "0 STATUS 1 0 0 1 3", "3 STATUS 1 1 0 1 0", "6 STATUS 0 0 0 0 0", "9 STATUS 0 0 0 0 0",
        "12 STATUS 0 0 0 0 0", "TIMELINE 5 0",
    ]


def test_status_only_when_it_changed_with_units_on_hand():
    # The same run with units on hand: 5 at 0, 3 at 3 (T1 left L1 at 2), 0 at 6 (T2 left at 4). With CHANGED the
    # statuses of 9 and 12 equal that of 6: skipped.
    spec = spec_of(pickers=1, pick_ticks=2, features={"holds": {"tasks": "KEEP"},
                                                      "timeline": {"every": 3, "stock": "ONHAND",
                                                                   "repeat": "CHANGED"}})
    assert statuses(run(spec, WORKLOAD)) == [
        "0 STATUS 1 0 0 1 5", "3 STATUS 1 1 0 1 3", "6 STATUS 0 0 0 0 0", "TIMELINE 3 2",
    ]


def test_status_comes_after_the_late_orders_of_the_tally_step():
    # Every 4 ticks. aaa takes 1 bolt (T1) at 0 and P1 picks it from 0 to 3. bbb (due 4) takes 1 bolt (T2) at 0,
    # which waits. Status at 0: 2 open, need 0, 1 waiting task, P1 busy, 1 free. P1 begins T2 at 3 (until 6). In the
    # tally step of 4, bbb is late and closes first: T2 is dropped, P1 becomes IDLE. Status at 4: no open order,
    # nothing waiting, no busy picker, 2 free (L1 has 2 on hand after T1).
    spec = spec_of(pickers=1, pick_ticks=3, features={"due": {"late": "CLOSE"},
                                                      "timeline": {"every": 4, "stock": "FREE", "repeat": "ALL"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1 due=4
        END at=6
    """)
    assert "4 CLOSED bbb" in out
    assert statuses(out) == ["0 STATUS 2 0 1 1 1", "4 STATUS 0 0 0 0 2", "TIMELINE 2 0"]


def test_timeline_smoke_and_witnesses():
    smoke(["timeline", "cancel", "expiry", "breaks", "holds", "putaway", "batching", "reserve", "due"])
    found = witnessed_changes("timeline")
    assert found.get("add", 0) >= 8, found
    for key in ("The stock of a `STATUS` event is", "A `STATUS` event is", "The status of the warehouse is"):
        assert found.get(key, 0) >= 6, (key, found)
