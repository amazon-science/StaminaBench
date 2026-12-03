"""Line counts: the policy LINES, which lines count and the direction of the ranking, on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO_TICKS = """
    RECEIVE at=0 item=bolt qty=1
    ORDER at=0 name=aaa prio=1 lines=bolt:1,nut:1,pin:1
    ORDER at=0 name=bbb prio=1 lines=nut:1,pin:2
    RECEIVE at=1 item=nut qty=1
    END at=2
"""


@pytest.mark.parametrize("count, first, taker", [
    # Tick 0: only aaa can take a unit, its bolt, whatever the ranking. Tick 1, one nut for aaa and bbb.
    # NEEDED: aaa's bolt line has a need of 0, so both orders count 2 lines; aaa needs 2 and bbb 3: aaa first.
    ("NEEDED", "FEWEST", "aaa"),
    ("NEEDED", "MOST", "aaa"),
    # ALL: aaa has 3 lines and bbb 2: the fewest first takes bbb, the most first aaa.
    ("ALL", "FEWEST", "bbb"),
    ("ALL", "MOST", "aaa"),
])
def test_line_counts(count, first, taker):
    spec = spec_of(pickers=1, policy="LINES", features={"lines": {"count": count, "first": first}})
    out = run(spec, TWO_TICKS)
    # At the tally of tick 1 both orders still need units, so both waits are 2. The nut that is left is needed by
    # the order that did not take it.
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 PLACED aaa 3", "0 PLACED bbb 3", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L2 nut 1", f"1 ALLOC T2 {taker} nut 1 L2", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 3 - 2", "ORDER bbb OPEN 0 3 - 2",
        "ITEM bolt 0 0 0", "ITEM nut 1 1 1", "ITEM pin 0 0 3", "PICKER P1 1 2",
    ]


def test_a_line_added_by_an_amend_counts():
    # Before the amend, aaa (1 line, need 1) would come before bbb (1 line, need 2). The amend gives aaa a second
    # line, so bbb, with 1 line, comes first and takes the only bolt.
    spec = spec_of(pickers=1, policy="LINES", features={"amend": {"new": "ADD", "cut": "DROP"},
                                                       "lines": {"count": "NEEDED", "first": "FEWEST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        AMEND at=0 name=aaa item=pin qty=1
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 AMENDED aaa pin 1", "0 ALLOC T1 bbb bolt 1 L1",
        "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 2 - 1", "ORDER bbb OPEN 0 2 - 1", "ITEM bolt 1 1 2", "ITEM pin 0 0 1",
        "PICKER P1 0 1", "AMENDS 1 0 0",
    ]


def test_a_kit_line_counts_as_its_part_lines():
    # The kit line box:1 makes the lines bolt 1 and nut 1, so aaa has 2 lines and bbb (bolt:3) 1 line: bbb comes
    # first and takes the only bolt, although aaa's command had a single line and the smaller need.
    spec = spec_of(pickers=1, policy="LINES", features={"kits": {"ship": "APART", "place": "INLINE"},
                                                       "lines": {"count": "ALL", "first": "FEWEST"}})
    out = run(spec, """
        KIT at=0 item=box parts=bolt:1,nut:1
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=aaa prio=1 lines=box:1
        ORDER at=0 name=bbb prio=1 lines=bolt:3
        END at=1
    """)
    assert out == [
        "0 KIT box 2", "0 RECEIVE L1 bolt 1", "0 PLACED aaa 2", "0 PLACED bbb 3", "0 ALLOC T1 bbb bolt 1 L1",
        "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 2 - 1 1", "ORDER bbb OPEN 0 3 - 1 0", "ITEM bolt 1 1 3", "ITEM nut 0 0 1",
        "PICKER P1 0 1",
    ]


def test_lines_smoke_and_witnesses():
    smoke(["lines", "amend", "kits", "subs", "rush", "topup", "holds", "returns", "caps", "lineorder"], n_specs=10,
          n_workloads=10)
    found = witnessed_changes("lines")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 5 for v in found.values()), found
