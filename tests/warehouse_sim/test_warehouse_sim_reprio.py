"""Priority changes on hand-derived workloads: the failures, FAIL, KEEP and DROP for a less urgent priority, the
PRIORITY policy and the aging count."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=4
    ORDER at=0 name=aaa prio=1 lines=bolt:2
    ORDER at=0 name=bbb prio=2 lines=bolt:2
    PRIO at=1 name=bbb prio=3
    ORDER at=1 name=ccc prio=2 lines=bolt:2
    END at=6
"""
START = ["0 RECEIVE L1 bolt 4", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1",
         "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1"]


def test_prio_failures_and_the_priority_policy():
    # bbb becomes priority 1 and aaa priority 3 before the allocation step of 0, so bbb takes the 2 bolts. zzz is
    # no order, and bbb has priority 1 already.
    spec = spec_of(pickers=1, policy="PRIORITY", features={"reprio": {"down": "KEEP"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=2 lines=bolt:2
        PRIO at=0 name=bbb prio=1
        PRIO at=0 name=aaa prio=3
        PRIO at=0 name=zzz prio=1
        PRIO at=0 name=bbb prio=1
        PRIO at=2 name=bbb prio=2
        END at=3
    """) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PRIO bbb 1", "0 PRIO aaa 3",
        "0 PRIO_FAILED zzz", "0 PRIO_FAILED bbb", "0 ALLOC T1 bbb bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP bbb 2 0",
        "2 PRIO_FAILED bbb",
        "END 3", "ORDER aaa OPEN 0 2 - 3 1", "ORDER bbb SHIPPED 2 2 1 0 1", "ITEM bolt 0 0 2", "PICKER P1 1 1",
    ]


def test_prio_drop_gives_up_the_waiting_tasks():
    # At 1 bbb becomes priority 3 and its waiting T2 is dropped, so ccc, now more urgent than bbb, takes L1's last
    # 2 bolts. bbb waits from then on.
    spec = spec_of(pickers=1, pick_ticks=2, policy="PRIORITY", features={"reprio": {"down": "DROP"}})
    assert run(spec, WORKLOAD) == START + [
        "1 PRIO bbb 3", "1 PLACED ccc 2", "1 ALLOC T3 ccc bolt 2 L1",
        "2 PICKED P1 T1", "2 PICK P1 T3", "2 SHIP aaa 2 0",
        "4 PICKED P1 T3", "4 SHIP ccc 2 0",
        "END 6", "ORDER aaa SHIPPED 2 2 2 0 0", "ORDER bbb OPEN 0 2 - 5 1", "ORDER ccc SHIPPED 2 2 4 0 0",
        "ITEM bolt 0 0 2", "PICKER P1 2 4",
    ]


def test_prio_keep_and_fail():
    # KEEP: bbb keeps T2, so ccc finds no free bolt. FAIL: the PRIO to a less urgent priority fails, with the same
    # result otherwise.
    end = ["2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 2 0", "4 PICKED P1 T2", "4 SHIP bbb 2 0", "END 6"]
    spec = spec_of(pickers=1, pick_ticks=2, policy="PRIORITY", features={"reprio": {"down": "KEEP"}})
    assert run(spec, WORKLOAD) == START + ["1 PRIO bbb 3", "1 PLACED ccc 2"] + end + [
        "ORDER aaa SHIPPED 2 2 2 0 0", "ORDER bbb SHIPPED 2 2 4 0 1", "ORDER ccc OPEN 0 2 - 5 0", "ITEM bolt 0 0 2",
        "PICKER P1 2 4"]
    spec = spec_of(pickers=1, pick_ticks=2, policy="PRIORITY", features={"reprio": {"down": "FAIL"}})
    assert run(spec, WORKLOAD) == START + ["1 PRIO_FAILED bbb", "1 PLACED ccc 2"] + end + [
        "ORDER aaa SHIPPED 2 2 2 0 0", "ORDER bbb SHIPPED 2 2 4 0 0", "ORDER ccc OPEN 0 2 - 5 0", "ITEM bolt 0 0 2",
        "PICKER P1 2 4"]


def test_prio_starts_the_aging_count_again():
    # Aging every 2 tally steps. aaa's count is 1 after the tally of 0; the PRIO at 1 sets it to 0, so it reaches
    # 2 at the tally of 2, not 1, and aaa is promoted from 2 to 1 then.
    spec = spec_of(pickers=1, features={"aging": {"every": 2, "clock": "AGE", "reset": "PROMOTE"},
                                        "reprio": {"down": "KEEP"}})
    assert run(spec, """
        ORDER at=0 name=aaa prio=3 lines=bolt:1
        PRIO at=1 name=aaa prio=2
        END at=6
    """) == [
        "0 PLACED aaa 1", "1 PRIO aaa 2", "2 PROMOTE aaa 1",
        "END 6", "ORDER aaa OPEN 0 1 - 6 1 1", "ITEM bolt 0 0 1", "PICKER P1 0 0",
    ]


def test_reprio_smoke_and_witnesses():
    smoke(["reprio", "aging", "holds", "safety", "preempt", "waves", "rush", "topup", "noskip", "damage"],
          n_specs=12, n_workloads=12)
    found = witnessed_changes("reprio")
    assert found.get("add", 0) >= 8, found
    assert sum(v for k, v in found.items() if k != "add") >= 15, found
