"""Pinning on hand-checked workloads: the step U, the modes ONLY and PREFER, a station without a machine of the pin
number, preemption on the pin machine only, the restrictions of Eligibility and Last machine that win, and a pin that
holds again after a failed inspection."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WAITING = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=0 name=bbb prio=5 route=A1,U1,A2
    RELEASE at=1 name=ccc prio=5 route=A2
"""


def test_only_mode_waits_for_the_pin_machine():
    spec = spec_of(stations=(2,), features={"pinning": {"missing": "ANY", "mode": "ONLY"}})
    # aaa takes A1 and bbb A2 at 0. At 1 bbb ends its first operation, takes U1 (PIN) and enters the queue of A at
    # once (same station). Its pin machine A1 holds aaa, so bbb stays in the queue and ccc, after it in queue order,
    # starts on the idle A2. bbb starts on A1 when aaa leaves it at 3.
    assert run(spec, WAITING) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH bbb A2", "1 PIN bbb 1", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A", "1 START ccc A2",
        "3 FINISH aaa A1", "3 DONE aaa", "3 FINISH ccc A2", "3 DONE ccc", "3 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 3 2", "JOB ccc DONE 3 2 0", "MACHINE A1 5 2",
        "MACHINE A2 3 2", "PINS A1 1", "PINS A2 0",
    ]


def test_prefer_mode_starts_elsewhere_while_the_pin_machine_is_busy():
    spec = spec_of(stations=(2,), features={"pinning": {"missing": "ANY", "mode": "PREFER"}})
    # At 1 the pin machine A1 of bbb holds aaa, so it does not count as idle and bbb can start on A2, which it does
    # as the first job of the queue; ccc waits. At 3 aaa and bbb end (A1 first in machine order) and ccc takes A1.
    assert run(spec, WAITING) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH bbb A2", "1 PIN bbb 1", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A", "1 START bbb A2",
        "3 FINISH aaa A1", "3 DONE aaa", "3 FINISH bbb A2", "3 DONE bbb", "3 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 3 3 0", "JOB ccc DONE 5 2 2", "MACHINE A1 5 2",
        "MACHINE A2 3 2", "PINS A1 0", "PINS A2 1",
    ]


def test_prefer_mode_keeps_the_job_on_an_idle_pin_machine():
    spec = spec_of(stations=(2,), features={"pinning": {"missing": "ANY", "mode": "PREFER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,U2,A1
    """)
    # At 1 both machines are idle: the pin machine A2 counts as idle, so aaa can start only on it, although A1 comes
    # first in machine order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PIN aaa 2", "1 QUEUE aaa A", "1 START aaa A2",
        "2 FINISH aaa A2", "2 DONE aaa",
        "END 2", "JOB aaa DONE 2 2 0", "MACHINE A1 1 1", "MACHINE A2 1 1", "PINS A1 0", "PINS A2 1",
    ]


def test_station_without_a_machine_of_the_pin_number():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1,U3,A2
        RELEASE at=0 name=bbb prio=5 route=A4
    """
    # A has no machine A3. With TOP the pin machine is A2, which holds bbb until 4: aaa waits in the queue from 1 to
    # 3 while A1 is idle, starts on A2 at 4 and ends at 6.
    top = spec_of(stations=(2,), features={"pinning": {"missing": "TOP", "mode": "ONLY"}})
    assert run(top, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 PIN aaa 3", "1 QUEUE aaa A",
        "4 FINISH bbb A2", "4 DONE bbb", "4 START aaa A2",
        "6 FINISH aaa A2", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 3 3", "JOB bbb DONE 4 4 0", "MACHINE A1 1 1", "MACHINE A2 6 2", "PINS A1 0",
        "PINS A2 1",
    ]
    # With ANY the operation has no pin machine at A: aaa starts on the idle A1 at once. Its start still counts in
    # the PINS line, as its operation is pinned.
    any_ = spec_of(stations=(2,), features={"pinning": {"missing": "ANY", "mode": "ONLY"}})
    assert run(any_, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 PIN aaa 3", "1 QUEUE aaa A", "1 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa",
        "4 FINISH bbb A2", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 4 0", "MACHINE A1 3 2", "MACHINE A2 4 1", "PINS A1 1",
        "PINS A2 0",
    ]


def test_pinned_job_preempts_only_on_its_pin_machine():
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"pinning": {"missing": "ANY", "mode": "ONLY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A3
        RELEASE at=0 name=bbb prio=1 route=A3
        RELEASE at=0 name=top prio=9 route=B1,U1,A2
    """)
    # At 1 top enters the queue of A pinned to A1: no machine of A is idle, and it can preempt only aaa on A1 (4),
    # not bbb (1), the least urgent job of A. The dispatch step repeats: aaa, unpinned, preempts bbb on A2 and goes on
    # with its 2 ticks left; bbb starts on A1 when top and aaa end at 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE top", "0 QUEUE top B",
        "0 START aaa A1", "0 START bbb A2", "0 START top B1",
        "1 FINISH top B1", "1 PIN top 1", "1 QUEUE top A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START top A1",
        "1 PREEMPT bbb A2", "1 QUEUE bbb A", "1 START aaa A2",
        "3 FINISH top A1", "3 DONE top", "3 FINISH aaa A2", "3 DONE aaa", "3 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 3 2", "JOB top DONE 3 3 0", "MACHINE A1 5 3",
        "MACHINE A2 3 2", "MACHINE B1 1 1", "PINS A1 1", "PINS A2 0", "PINS B1 0",
    ]


def test_eligibility_and_waiting_last_machine_win_over_the_pin():
    # only=2 wins: aaa starts its pinned operation on A2, not on its pin machine A1, which is idle.
    elig = spec_of(stations=(2,), features={"eligibility": {"missing": "ANY"},
                                            "pinning": {"missing": "ANY", "mode": "ONLY"}})
    assert run(elig, "RELEASE at=0 name=aaa prio=5 route=A2,U1,A2 only=2") == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A2",
        "2 FINISH aaa A2", "2 PIN aaa 1", "2 QUEUE aaa A", "2 START aaa A2",
        "4 FINISH aaa A2", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 4 0", "MACHINE A1 0 0", "MACHINE A2 4 2", "PINS A1 0", "PINS A2 1",
    ]
    workload = "RELEASE at=0 name=aaa prio=5 route=A1,U2,A1"
    # When jobs wait for their last machine, aaa, back at A with the last machine A1, starts on A1: the pin to A2
    # does not restrict it.
    waits = spec_of(stations=(2,), features={"lastmachine": {"wait": True},
                                             "pinning": {"missing": "ANY", "mode": "ONLY"}})
    assert run(waits, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PIN aaa 2", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 DONE aaa",
        "END 2", "JOB aaa DONE 2 2 0", "MACHINE A1 2 2", "MACHINE A2 0 0", "PINS A1 1", "PINS A2 0",
    ]
    # When it only prefers its last machine, that preference chooses among the machines it can start on: only A2.
    prefers = spec_of(stations=(2,), features={"lastmachine": {"wait": False},
                                               "pinning": {"missing": "ANY", "mode": "ONLY"}})
    assert run(prefers, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PIN aaa 2", "1 QUEUE aaa A", "1 START aaa A2",
        "2 FINISH aaa A2", "2 DONE aaa",
        "END 2", "JOB aaa DONE 2 2 0", "MACHINE A1 1 1", "MACHINE A2 1 1", "PINS A1 0", "PINS A2 1",
    ]


def test_reserve_of_the_top_machine_wins_over_the_pin_of_a_job_that_is_not_urgent():
    spec = spec_of(stations=(2,), urgent="HIGH", features={"reserve": {"prio": 5, "kept": "TOP"},
                                                           "pinning": {"missing": "ANY", "mode": "ONLY"}})
    workload = "RELEASE at=0 name=aaa prio={} route=A1,U2,A1"
    # A2 is kept for urgent jobs (priority 5 or more). aaa with priority 2 is not urgent: its pin to A2, the kept
    # machine, does not restrict it, so it starts its pinned operation on A1 instead of never starting.
    assert run(spec, workload.format(2)) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PIN aaa 2", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 DONE aaa",
        "END 2", "JOB aaa DONE 2 2 0", "MACHINE A1 2 2", "MACHINE A2 0 0", "RESERVE A 0", "PINS A1 1", "PINS A2 0",
    ]
    # With priority 7 it is urgent, and the pin holds: it starts on A2.
    assert run(spec, workload.format(7)) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PIN aaa 2", "1 QUEUE aaa A", "1 START aaa A2",
        "2 FINISH aaa A2", "2 DONE aaa",
        "END 2", "JOB aaa DONE 2 2 0", "MACHINE A1 1 1", "MACHINE A2 1 1", "RESERVE A 0", "PINS A1 0", "PINS A2 1",
    ]


def test_pin_holds_again_after_a_failed_inspection():
    spec = spec_of(stations=(2,), features={
        "inspection": {"every": 2, "retries": 1, "counter": "FACTORY", "rework": "TAIL"},
        "pinning": {"missing": "ANY", "mode": "ONLY"}})
    out = run(spec, """
        RELEASE at=0 name=bbb prio=5 route=A1,Q,A1
        RELEASE at=0 name=aaa prio=5 route=A1,U2,A1,Q,A1
    """)
    # bbb passes the first inspection at 1; aaa, pinned to A2, starts there. Its inspection at 2 is the second one
    # and fails: aaa takes its pinned operation again, without a new PIN, and starts on A2 again although A1 comes
    # first. After the third inspection passes, its last operation is not pinned and takes A1.
    assert out == [
        "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE aaa", "0 QUEUE aaa A", "0 START bbb A1", "0 START aaa A2",
        "1 FINISH bbb A1", "1 PASS bbb", "1 QUEUE bbb A", "1 FINISH aaa A2", "1 PIN aaa 2", "1 QUEUE aaa A",
        "1 START bbb A1", "1 START aaa A2",
        "2 FINISH bbb A1", "2 DONE bbb", "2 FINISH aaa A2", "2 FAIL aaa", "2 QUEUE aaa A", "2 START aaa A2",
        "3 FINISH aaa A2", "3 PASS aaa", "3 QUEUE aaa A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa",
        "END 4", "JOB bbb DONE 2 2 0 0", "JOB aaa DONE 4 4 0 1", "MACHINE A1 3 3", "MACHINE A2 3 3", "PINS A1 0",
        "PINS A2 2",
    ]


def test_pinning_smoke_and_witnesses():
    smoke(["pinning"], n_specs=8, n_workloads=10)
    smoke(["pinning", "eligibility", "lastmachine", "reserve", "tooling", "breakdowns", "reroute", "inspection",
           "alternates", "replace", "defects"], n_specs=8, n_workloads=10, seed=3)
    found = witnessed_changes("pinning", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("At a station without a machine of its pin number, a pinned job", 0) >= 4, found
    assert found.get("A pinned job", 0) >= 5, found
