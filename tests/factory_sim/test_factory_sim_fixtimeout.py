"""Fixture timeouts on hand-checked workloads: a timeout that wakes the job, a take before the timeout, a scrapped job
whose clean-up hands over its other fixture and ends an inheritance, the turn of the timeouts in the wakeups step,
and cancels before the timeout under both orders of the wakeups and commands steps."""

import pytest
from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

FIXTURES = {"counts": [1, 1], "handoff": "FIFO"}


def timeout(t=3, mode="WAKE", order="BEGUN"):
    return {"timeout": t, "mode": mode, "order": order}


def test_timeout_wakes_the_job_and_a_take_before_it_cancels_it():
    spec = spec_of(stations=(1, 1, 1), features={"fixtures": FIXTURES, "fixtimeout": timeout()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,A6,R1,A1
        RELEASE at=0 name=bbb prio=5 route=B1,F1,B1,R1,B1
        RELEASE at=0 name=ddd prio=5 route=C5,F1,C1
    """)
    # aaa holds fixture 1 from 1 to 7. bbb begins to wait for it at 1 and times out in the wakeups step of 1 + 3 = 4:
    # it goes on without the fixture, so its R1 at 5 does nothing. ddd begins to wait at 5 and takes the fixture at
    # 7, before its timeout of 8.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ddd", "0 QUEUE ddd C",
        "0 START aaa A1", "0 START bbb B1", "0 START ddd C1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 FINISH bbb B1", "1 WAIT bbb FIXTURE",
        "1 START aaa A1",
        "4 TIMEOUT bbb 1", "4 WAKE bbb", "4 QUEUE bbb B", "4 START bbb B1",
        "5 FINISH bbb B1", "5 QUEUE bbb B", "5 FINISH ddd C1", "5 WAIT ddd FIXTURE", "5 START bbb B1",
        "6 FINISH bbb B1", "6 DONE bbb",
        "7 FINISH aaa A1", "7 RETURN aaa 1", "7 TAKE ddd 1", "7 WAKE ddd", "7 QUEUE ddd C", "7 QUEUE aaa A",
        "7 START aaa A1", "7 START ddd C1",
        "8 FINISH aaa A1", "8 DONE aaa", "8 FINISH ddd C1", "8 DONE ddd", "8 RETURN ddd 1",
        "END 8", "JOB aaa DONE 8 8 0 0", "JOB bbb DONE 6 3 0 1", "JOB ddd DONE 8 6 0 0",
        "MACHINE A1 8 3", "MACHINE B1 3 3", "MACHINE C1 6 2", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_scrapped_waiter_hands_over_its_fixture_and_ends_the_inheritance():
    spec = spec_of(stations=(1, 1, 1), rule="PRIORITY", preempt=False, urgent="HIGH",
                   features={"fixtures": FIXTURES, "fixinherit": {"reach": "DIRECT", "mode": "MOST"},
                             "fixtimeout": timeout(mode="SCRAP")})
    out = run(spec, """
        RELEASE at=0 name=hhh prio=2 route=A1,F1,B1,R1,B1
        RELEASE at=0 name=fff prio=1 route=B5
        RELEASE at=0 name=www prio=8 route=C1,F2,C1,F1,C1
        RELEASE at=0 name=zzz prio=4 route=C1,F2,C1
        RELEASE at=1 name=mmm prio=5 route=B1
    """)
    # www holds fixture 2 and waits for fixture 1, which hhh holds, from 2; zzz waits for fixture 2 from 3. hhh
    # inherits 8 - 2 = 6 levels in the run steps of 2, 3 and 4. At 5 www times out and is scrapped, and its clean-up
    # hands fixture 2 to zzz, before zzz's own timeout of 6. In the dispatch step of 5, hhh is back to priority 2, so
    # mmm (5) starts first on B1.
    assert out == [
        "0 RELEASE hhh", "0 QUEUE hhh A", "0 RELEASE fff", "0 QUEUE fff B", "0 RELEASE www", "0 QUEUE www C",
        "0 RELEASE zzz", "0 QUEUE zzz C", "0 START hhh A1", "0 START fff B1", "0 START www C1",
        "1 FINISH hhh A1", "1 TAKE hhh 1", "1 QUEUE hhh B", "1 FINISH www C1", "1 TAKE www 2", "1 QUEUE www C",
        "1 RELEASE mmm", "1 QUEUE mmm B", "1 START www C1",
        "2 FINISH www C1", "2 WAIT www FIXTURE", "2 START zzz C1",
        "3 FINISH zzz C1", "3 WAIT zzz FIXTURE",
        "5 FINISH fff B1", "5 DONE fff", "5 TIMEOUT www 1", "5 SCRAPPED www", "5 RETURN www 2", "5 TAKE zzz 2",
        "5 WAKE zzz", "5 QUEUE zzz C", "5 START mmm B1", "5 START zzz C1",
        "6 FINISH mmm B1", "6 DONE mmm", "6 FINISH zzz C1", "6 DONE zzz", "6 RETURN zzz 2", "6 START hhh B1",
        "7 FINISH hhh B1", "7 RETURN hhh 1", "7 QUEUE hhh B", "7 START hhh B1",
        "8 FINISH hhh B1", "8 DONE hhh",
        "END 8", "JOB hhh DONE 8 3 5 18 0", "JOB fff DONE 5 5 0 0 0", "JOB www SCRAPPED 5 2 0 0 1",
        "JOB zzz DONE 6 2 2 0 0", "JOB mmm DONE 6 1 4 0 0", "MACHINE A1 1 1", "MACHINE B1 8 4", "MACHINE C1 4 4",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


ORDER_WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A1,F1,A8
    RELEASE at=0 name=bbb prio=5 route=B2,F1,C1
    RELEASE at=0 name=ccc prio=5 route=C1,W4,C1
    RELEASE at=0 name=ddd prio=5 route=C2,W2,C1
"""
ORDER_HEAD = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc C",
    "0 RELEASE ddd", "0 QUEUE ddd C", "0 START aaa A1", "0 START bbb B1", "0 START ccc C1",
    "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 FINISH ccc C1", "1 WAIT ccc CURE", "1 START aaa A1",
    "1 START ddd C1",
    "2 FINISH bbb B1", "2 WAIT bbb FIXTURE",
    "3 FINISH ddd C1", "3 WAIT ddd CURE",
]
WAKES = {"ccc": ["5 WAKE ccc", "5 QUEUE ccc C"], "bbb": ["5 TIMEOUT bbb 1", "5 WAKE bbb", "5 QUEUE bbb C"],
         "ddd": ["5 WAKE ddd", "5 QUEUE ddd C"]}


@pytest.mark.parametrize("order, turns", [
    ("BEGUN", ["ccc", "bbb", "ddd"]),
    ("FIRST", ["bbb", "ccc", "ddd"]),
    ("LAST", ["ccc", "ddd", "bbb"]),
])
def test_turn_of_the_timeouts_in_the_wakeups_step(order, turns):
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", features={"fixtures": FIXTURES, "fixtimeout": timeout(order=order)})
    out = run(spec, ORDER_WORKLOAD)
    # Three waits end in the wakeups step of 5: ccc's cure (begun at 1), bbb's timeout (its wait began at 2) and
    # ddd's cure (begun at 3). The timeout takes its turn by the order in which the waits began (BEGUN), before the
    # other waits (FIRST) or after them (LAST). The jobs enter the queue of C in that order, and C1 serves them in
    # FIFO order, one per tick.
    first, second, third = turns
    finish = {name: 6 + n for n, name in enumerate(turns)}
    queued = {"ccc": 0, "bbb": 0, "ddd": 1}  # ddd waited in the queue of C at 0
    for n, name in enumerate(turns):
        queued[name] += n
    assert out == ORDER_HEAD + [line for name in turns for line in WAKES[name]] + [
        f"5 START {first} C1",
        f"6 FINISH {first} C1", f"6 DONE {first}", f"6 START {second} C1",
        f"7 FINISH {second} C1", f"7 DONE {second}", f"7 START {third} C1",
        f"8 FINISH {third} C1", f"8 DONE {third}",
        "9 FINISH aaa A1", "9 DONE aaa", "9 RETURN aaa 1",
        "END 9", "JOB aaa DONE 9 9 0 0", f"JOB bbb DONE {finish['bbb']} 3 {queued['bbb']} 1",
        f"JOB ccc DONE {finish['ccc']} 2 {queued['ccc']} 0", f"JOB ddd DONE {finish['ddd']} 3 {queued['ddd']} 0",
        "MACHINE A1 9 2", "MACHINE B1 2 1", "MACHINE C1 6 5", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


@pytest.mark.parametrize("wake_first", [False, True])
def test_cancel_at_the_tick_of_the_timeout(wake_first):
    spec = spec_of(stations=(1, 1), wake_first=wake_first,
                   features={"fixtures": FIXTURES, "fixtimeout": timeout(), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,A6
        RELEASE at=0 name=bbb prio=5 route=B1,F1,B1
        CANCEL at=4 name=bbb
    """)
    # bbb's timeout comes in the wakeups step of 4. When the commands step comes first, bbb is cancelled while it
    # waits and never times out; when the wakeups step comes first, it times out, enters the queue of B, and is
    # cancelled there.
    middle = (["4 CANCELLED bbb"] if not wake_first else
              ["4 TIMEOUT bbb 1", "4 WAKE bbb", "4 QUEUE bbb B", "4 CANCELLED bbb"])
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 FINISH bbb B1", "1 WAIT bbb FIXTURE",
        "1 START aaa A1",
    ] + middle + [
        "7 FINISH aaa A1", "7 DONE aaa", "7 RETURN aaa 1",
        "END 7", "JOB aaa DONE 7 7 0 0", f"JOB bbb CANCELLED 4 1 0 {int(wake_first)}", "MACHINE A1 7 2",
        "MACHINE B1 1 1", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_fixtimeout_smoke_and_witnesses():
    smoke(["fixtimeout", "fixinherit", "tooling", "operators", "cancel", "setups"], n_specs=10, n_workloads=10,
          seed=1)
    found = witnessed_changes("fixtimeout", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A job that waits for a fixture", 0) >= 6, found
    assert found.get("The timeouts of waits for fixtures", 0) >= 3, found
    modes = found.get("A job whose wait for a fixture times out", 0) + found.get(
        "A job whose wait for a fixture times out is", 0)
    assert modes >= 6, found
