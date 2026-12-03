"""Fixture inheritance on hand-checked workloads: the rule order and preemption under PRIORITY, the end of the
inheritance when the waiter leaves, chains of holders with the LEVELS mode and the PRIORITY hand-over of fixtures,
cycles, and the inherited count."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def fixtures(handoff="FIFO"):
    return {"counts": [1, 1], "handoff": handoff}


def test_holder_inherits_in_rule_order_and_against_preemption():
    spec = spec_of(stations=(1, 1, 1), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"fixtures": fixtures(), "fixinherit": {"reach": "DIRECT", "mode": "MOST"},
                             "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=low prio=2 route=A1,F1,B4,R1,A1
        RELEASE at=0 name=top prio=8 route=C1,F1,C1
        RELEASE at=1 name=mid prio=5 route=B2
        RELEASE at=2 name=hot prio=6 route=B1
        CANCEL at=3 name=top
    """)
    # At 1 low takes fixture 1 (A1 comes before C1 in the completion step) and top waits for it, so low gets the
    # priority 8 of top: it starts at B before mid (5), and at 2 hot (6) cannot preempt it. The cancel of top at 3
    # takes it out of the wait queue, low is back to 2, and hot preempts it in the dispatch step of 3. low inherits
    # 8 - 2 = 6 levels in the run steps of 1 and 2.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 RELEASE top", "0 QUEUE top C", "0 START low A1", "0 START top C1",
        "1 FINISH low A1", "1 TAKE low 1", "1 QUEUE low B", "1 FINISH top C1", "1 WAIT top FIXTURE",
        "1 RELEASE mid", "1 QUEUE mid B", "1 START low B1",
        "2 RELEASE hot", "2 QUEUE hot B",
        "3 CANCELLED top", "3 PREEMPT low B1", "3 QUEUE low B", "3 START hot B1",
        "4 FINISH hot B1", "4 DONE hot", "4 START mid B1",
        "6 FINISH mid B1", "6 DONE mid", "6 START low B1",
        "8 FINISH low B1", "8 RETURN low 1", "8 QUEUE low A", "8 START low A1",
        "9 FINISH low A1", "9 DONE low",
        "END 9", "JOB low DONE 9 6 3 12", "JOB top CANCELLED 3 1 0 0", "JOB mid DONE 6 2 3 0",
        "JOB hot DONE 4 1 1 0", "MACHINE A1 2 2", "MACHINE B1 7 4", "MACHINE C1 1 1",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


CHAIN_WORKLOAD = """
    RELEASE at=0 name=hhh prio=9 route=A1,F1,A5,R1,A1
    RELEASE at=0 name=www prio=6 route=B1,F2,B1,F1,B1
    RELEASE at=0 name=xxx prio=6 route=C1,F1,C1
    RELEASE at=0 name=zzz prio=7 route=C2,F2,C1
"""


def chain_spec(reach):
    return spec_of(stations=(1, 1, 1), rule="FIFO", urgent="LOW",
                   features={"fixtures": fixtures("PRIORITY"), "fixinherit": {"reach": reach, "mode": "LEVELS"}})


def test_chain_levels_and_priority_hand_over():
    out = run(chain_spec("CHAIN"), CHAIN_WORKLOAD)
    # A smaller number is more urgent. hhh holds fixture 1 from 1 to 6, www holds fixture 2 from 1. xxx waits for
    # fixture 1 from 1, www from 2, zzz waits for fixture 2 from 3. With chains, hhh has 1, 2, 3, 3, 3 waiters in the
    # run steps of 1 to 5 (zzz through www): 12 levels. www has 1 waiter (zzz) from 3 to 5, so at the return of 6 it
    # is 6 - 1 = 5, more urgent than xxx (6) though xxx came first: www takes the fixture. In the run step of 6 www
    # holds both types and has 2 waiters: 5 levels in all. Its clean-up at 7 returns type 1 to xxx, then type 2 to
    # zzz, and both enter the queue of C in that order.
    assert out == [
        "0 RELEASE hhh", "0 QUEUE hhh A", "0 RELEASE www", "0 QUEUE www B", "0 RELEASE xxx", "0 QUEUE xxx C",
        "0 RELEASE zzz", "0 QUEUE zzz C", "0 START hhh A1", "0 START www B1", "0 START xxx C1",
        "1 FINISH hhh A1", "1 TAKE hhh 1", "1 QUEUE hhh A", "1 FINISH www B1", "1 TAKE www 2", "1 QUEUE www B",
        "1 FINISH xxx C1", "1 WAIT xxx FIXTURE", "1 START hhh A1", "1 START www B1", "1 START zzz C1",
        "2 FINISH www B1", "2 WAIT www FIXTURE",
        "3 FINISH zzz C1", "3 WAIT zzz FIXTURE",
        "6 FINISH hhh A1", "6 RETURN hhh 1", "6 TAKE www 1", "6 WAKE www", "6 QUEUE www B", "6 QUEUE hhh A",
        "6 START hhh A1", "6 START www B1",
        "7 FINISH hhh A1", "7 DONE hhh", "7 FINISH www B1", "7 DONE www", "7 RETURN www 1", "7 TAKE xxx 1",
        "7 WAKE xxx", "7 QUEUE xxx C", "7 RETURN www 2", "7 TAKE zzz 2", "7 WAKE zzz", "7 QUEUE zzz C",
        "7 START xxx C1",
        "8 FINISH xxx C1", "8 DONE xxx", "8 RETURN xxx 1", "8 START zzz C1",
        "9 FINISH zzz C1", "9 DONE zzz", "9 RETURN zzz 2",
        "END 9", "JOB hhh DONE 7 7 0 12", "JOB www DONE 7 3 0 5", "JOB xxx DONE 8 2 0 0", "JOB zzz DONE 9 3 2 0",
        "MACHINE A1 7 3", "MACHINE B1 3 3", "MACHINE C1 5 4", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_direct_counts_only_the_wait_queues_of_held_types():
    out = run(chain_spec("DIRECT"), CHAIN_WORKLOAD)
    # Without chains zzz does not wait for hhh: hhh has 1 waiter at 1 and 2 waiters from 2 to 5 (9 levels). www still
    # waits for nobody else than zzz, so the hand-over and every event stay as with chains.
    assert out[-9] == "JOB hhh DONE 7 7 0 9"
    assert out[:-9] == run(chain_spec("CHAIN"), CHAIN_WORKLOAD)[:-9]


def test_cycle_of_holders_counts_each_job_once_and_never_itself():
    spec = spec_of(stations=(1, 1), rule="FIFO", urgent="HIGH",
                   features={"fixtures": fixtures(), "fixinherit": {"reach": "CHAIN", "mode": "LEVELS"},
                             "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A1,F1,A1,F2,A1
        RELEASE at=0 name=bbb prio=7 route=B1,F2,B1,F1,B1
        CANCEL at=5 name=aaa
    """)
    # From 2 aaa holds 1 and waits for 2, bbb holds 2 and waits for 1: each one waits for the other, and the chain
    # back to the job itself does not count, so each one has 1 waiter and inherits 1 level in the run steps of 2 to
    # 4. The cancel of aaa at 5 returns its fixture 1 to bbb.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 FINISH bbb B1", "1 TAKE bbb 2", "1 QUEUE bbb B",
        "1 START aaa A1", "1 START bbb B1",
        "2 FINISH aaa A1", "2 WAIT aaa FIXTURE", "2 FINISH bbb B1", "2 WAIT bbb FIXTURE",
        "5 CANCELLED aaa", "5 RETURN aaa 1", "5 TAKE bbb 1", "5 WAKE bbb", "5 QUEUE bbb B", "5 START bbb B1",
        "6 FINISH bbb B1", "6 DONE bbb", "6 RETURN bbb 1", "6 RETURN bbb 2",
        "END 6", "JOB aaa CANCELLED 5 2 0 3", "JOB bbb DONE 6 3 0 3", "MACHINE A1 2 2", "MACHINE B1 3 3",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_fixinherit_smoke_and_witnesses():
    smoke(["fixinherit", "fixtimeout", "tooling", "operators", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("fixinherit", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A job for which other jobs wait", 0) >= 6, found
    assert found.get("A job that holds a fixture", 0) >= 4, found
