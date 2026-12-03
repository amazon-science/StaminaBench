"""Backlogs on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_backlog_of_tasks_ends_below_the_limit():
    # At the tally step of 0, T2, T3 and T4 wait (3 tasks, 6 units) and P1 is busy: BACKLOG 3 6 0. At 1 only T3 and
    # T4 wait: 2 < 3, the backlog ends after 1 tally step. The largest queue, 3 tasks, was first reached at 0.
    spec = spec_of(pickers=1, features={"backlog": {"limit": 3, "count": "TASKS", "end": "BELOW"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=10
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        ORDER at=0 name=ccc prio=1 lines=bolt:1
        ORDER at=0 name=ddd prio=1 lines=bolt:3
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 PLACED ccc 1", "0 PLACED ddd 3",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 2 L1", "0 ALLOC T3 ccc bolt 1 L1",
        "0 ALLOC T4 ddd bolt 3 L1", "0 PICK P1 T1", "0 BACKLOG 3 6 0",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0", "1 BACKLOG_END 1",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP bbb 2 0",
        "3 PICKED P1 T3", "3 PICK P1 T4", "3 SHIP ccc 1 0",
        "4 PICKED P1 T4", "4 SHIP ddd 3 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 2 2 2 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ORDER ddd SHIPPED 3 3 4 0", "ITEM bolt 3 0 0", "PICKER P1 4 4", "BACKLOGS 1 1 3 0",
    ]


WORKLOAD_UNITS = """
    RECEIVE at=0 item=nut qty=20
    ORDER at=0 name=aaa prio=1 lines=nut:2
    ORDER at=0 name=bbb prio=1 lines=nut:3
    ORDER at=0 name=ccc prio=1 lines=nut:1
    ORDER at=2 name=ddd prio=1 lines=nut:4
    END at=7
"""
EVENTS_UNITS = [
    "0 RECEIVE L1 nut 20", "0 PLACED aaa 2", "0 PLACED bbb 3", "0 PLACED ccc 1", "0 ALLOC T1 aaa nut 2 L1",
    "0 ALLOC T2 bbb nut 3 L1", "0 ALLOC T3 ccc nut 1 L1", "0 PICK P1 T1",
    "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 2 0",
    "2 PICKED P1 T2", "2 PLACED ddd 4", "2 ALLOC T4 ddd nut 4 L1", "2 PICK P1 T3", "2 SHIP bbb 3 0",
    "3 PICKED P1 T3", "3 PICK P1 T4", "3 SHIP ccc 1 0",
    "4 PICKED P1 T4", "4 SHIP ddd 4 0",
]
REPORT_UNITS = ["END 7", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 2 0", "ORDER ccc SHIPPED 1 1 3 0",
                "ORDER ddd SHIPPED 4 4 4 0", "ITEM nut 10 0 0", "PICKER P1 4 4"]


def with_after(events, extra):
    """`events` with each (event, line) of `extra` inserted right after that event."""
    out = []
    for line in events:
        out.append(line)
        out += [e for after, e in extra if after == line]
    return out


def test_backlog_of_units_ends_when_the_queue_is_empty():
    # UNITS, limit 4: at 0, T2 and T3 wait with 4 units: BACKLOG 2 4 0. At 1 only T3 (1 unit) waits: not empty, the
    # backlog goes on; at 2 T4 (4 units) waits; at 3 the queue is empty: it ends after 3 tally steps (0, 1, 2).
    spec = spec_of(pickers=1, features={"backlog": {"limit": 4, "count": "UNITS", "end": "EMPTY"}})
    assert run(spec, WORKLOAD_UNITS) == with_after(EVENTS_UNITS, [
        ("0 PICK P1 T1", "0 BACKLOG 2 4 0"), ("3 SHIP ccc 1 0", "3 BACKLOG_END 3")]) + REPORT_UNITS + [
        "BACKLOGS 1 3 4 0"]
    # BELOW: the backlog ends at 1 (1 unit < 4), a new one begins at 2 (T4, 4 units) and ends at 3.
    spec = spec_of(pickers=1, features={"backlog": {"limit": 4, "count": "UNITS", "end": "BELOW"}})
    assert run(spec, WORKLOAD_UNITS) == with_after(EVENTS_UNITS, [
        ("0 PICK P1 T1", "0 BACKLOG 2 4 0"), ("1 SHIP aaa 2 0", "1 BACKLOG_END 1"),
        ("2 SHIP bbb 3 0", "2 BACKLOG 1 4 0"), ("3 SHIP ccc 1 0", "3 BACKLOG_END 1")]) + REPORT_UNITS + [
        "BACKLOGS 2 2 4 0"]


def test_backlog_counts_idle_pickers_and_lasts_to_the_end():
    # Picking first: at 0 the tasks are created after the picking step, so P1 is IDLE at the tally step, and P2 is
    # AWAY: BACKLOG 3 3 1. At 1, P1 began T1 and T4, T5 were created: 4 waiting tasks, the largest, first at 1. The
    # backlog has not ended at the end: 2 tally steps.
    spec = spec_of(pickers=2, pick_ticks=3, pick_first=True,
                   features={"breaks": {"mode": "NOW"}, "backlog": {"limit": 3, "count": "TASKS", "end": "BELOW"}})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=9
        ORDER at=0 name=aaa prio=1 lines=cog:1
        ORDER at=0 name=bbb prio=1 lines=cog:1
        ORDER at=0 name=ccc prio=1 lines=cog:1
        BREAK at=0 picker=P2 ticks=2
        ORDER at=1 name=ddd prio=1 lines=cog:1
        ORDER at=1 name=eee prio=1 lines=cog:2
        END at=2
    """)
    assert out == [
        "0 RECEIVE L1 cog 9", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 BREAK P2 2",
        "0 ALLOC T1 aaa cog 1 L1", "0 ALLOC T2 bbb cog 1 L1", "0 ALLOC T3 ccc cog 1 L1", "0 BACKLOG 3 3 1",
        "1 PLACED ddd 1", "1 PLACED eee 2", "1 PICK P1 T1", "1 ALLOC T4 ddd cog 1 L1", "1 ALLOC T5 eee cog 2 L1",
        "END 2", "ORDER aaa OPEN 0 1 - 0", "ORDER bbb OPEN 0 1 - 0", "ORDER ccc OPEN 0 1 - 0",
        "ORDER ddd OPEN 0 1 - 0", "ORDER eee OPEN 0 2 - 0", "ITEM cog 9 6 0", "PICKER P1 0 1 0",
        "PICKER P2 0 0 2", "BACKLOGS 1 2 4 1",
    ]


def test_backlog_smoke_and_witnesses():
    smoke(["backlog", "cancel", "expiry", "breaks"])
    found = witnessed_changes("backlog")
    assert found.get("add", 0) >= 7, found
    for key in ("A backlog", "Backlogs", "The size of the task queue is"):
        assert found.get(key, 0) >= 5, (key, found)
