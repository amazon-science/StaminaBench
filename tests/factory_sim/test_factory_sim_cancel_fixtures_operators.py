"""A pending cancel at the last operation of the route, and the example of Fixture inheritance when a smaller number is
more urgent, on hand-checked workloads. Two more tests check that random workloads can show two rules: the order FIRST
of Fixture timeouts, for which the workloads in focus take a long W step, and the rule BLOCK of Tooling, which one
operator that stays for the whole operation would hide, so that the parameters of Operators never take that
combination."""

import random

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections
from staminabench.benchmarks.factory_sim.engine import run_workload
from staminabench.benchmarks.factory_sim.features.operators import OperatorsDef
from staminabench.benchmarks.factory_sim.sessions import WorkloadGen, generate_workload

FIXTURES = {"counts": (1, 1), "handoff": "FIFO"}


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_pending_cancel_at_the_last_operation_cancels_instead_of_done():
    spec = spec_of(features={"cancel": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        CANCEL at=1 name=aaa
    """)
    # aaa starts A1 at 0 with 3 ticks, processed in the run steps of 0, 1 and 2. The CANCEL at 1 finds it on its
    # machine: CANCEL_PENDING. At 3 it ends A3, the last operation of its route. By Cancelling, right after its FINISH
    # the simulator writes CANCELLED instead of DONE, and the job does not finish its route.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 CANCEL_PENDING aaa",
        "3 FINISH aaa A1", "3 CANCELLED aaa",
        "END 3", "JOB aaa CANCELLED 3 3 0", "MACHINE A1 3 1", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]
    assert ("This holds also when the job leaves the machine because it ends the last operation of its route: the "
            "simulator writes `CANCELLED` instead of `DONE`, and the job does not finish its route.") in section(
        spec, "Cancelling")


def test_pending_cancel_of_a_held_job_at_the_last_operation():
    spec = spec_of(features={"cancel": {"mode": "AFTER"},
                             "hold": {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        HOLD at=1 name=aaa
        CANCEL at=2 name=aaa
    """)
    # aaa is on A1 from 0 to 3. The HOLD at 1 holds it on its machine, where it is processed as usual; the CANCEL at
    # 2 makes its cancel pending. At 3 it ends its last operation. By Hold, a held job that ends its last operation
    # would finish its route as usual, but by Cancelling its pending cancel comes first: CANCELLED right after its
    # FINISH, instead of DONE, and the job does not enter the state HELD.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 HELD aaa",
        "2 CANCEL_PENDING aaa",
        "3 FINISH aaa A1", "3 CANCELLED aaa",
        "END 3", "JOB aaa CANCELLED 3 3 0", "MACHINE A1 3 1", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]


def test_inherited_levels_when_a_smaller_number_is_more_urgent():
    spec = spec_of(rule="FIFO", urgent="LOW", features={
        "fixtures": FIXTURES, "fixinherit": {"mode": "MOST", "reach": "DIRECT"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=7 route=A1,F1,A3,R1,A1
        RELEASE at=1 name=bbb prio=3 route=B1,F1,B1
    """)
    # aaa ends A1 at 1, takes the only fixture of type 1 and starts A3 on A1 at once (A is the station of its last
    # operation, and the transfer is 0); bbb starts B1 at 1. At 2 bbb ends B1 and waits for type 1, held by aaa. In
    # the run steps of 2 and 3, bbb waits for aaa, so aaa gets the most urgent of 7 and 3, which is 3 (a smaller
    # number is more urgent): it inherits 4 levels, the levels by which 3 is more urgent than 7, each time, 8 in all.
    # At 4 aaa ends A3 and returns the fixture, which passes to bbb: bbb takes it and wakes, and goes on with its
    # route before aaa does. Both end their last operation at 5; bbb returns its fixture after DONE.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 RELEASE bbb", "1 QUEUE bbb B", "1 START aaa A1",
        "1 START bbb B1",
        "2 FINISH bbb B1", "2 WAIT bbb FIXTURE",
        "4 FINISH aaa A1", "4 RETURN aaa 1", "4 TAKE bbb 1", "4 WAKE bbb", "4 QUEUE bbb B", "4 QUEUE aaa A",
        "4 START aaa A1", "4 START bbb B1",
        "5 FINISH aaa A1", "5 DONE aaa", "5 FINISH bbb B1", "5 DONE bbb", "5 RETURN bbb 1",
        "END 5", "JOB aaa DONE 5 5 0 8", "JOB bbb DONE 5 2 0 0",
        "MACHINE A1 5 3", "MACHINE B1 2 2", "MACHINE C1 0 0", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]
    assert ("For example, a job of priority 7 that gets priority 3 by the inheritance rule inherits 4 levels."
            in section(spec, "Fixture inheritance"))
    high = spec_of(rule="FIFO", urgent="HIGH", features={
        "fixtures": FIXTURES, "fixinherit": {"mode": "LEVELS", "reach": "CHAIN"}})
    assert ("For example, a job of priority 3 that gets priority 7 by the inheritance rule inherits 4 levels."
            in section(high, "Fixture inheritance"))


def test_fixture_timeout_first_differs_from_begun_in_focus_workloads():
    # In this spec the timeout of 8 is longer than every cure of the core, which takes at most 5 ticks, and every move
    # of 2 ticks, so a wait that ends at the tick of a timeout began after the wait for the fixture, unless the route
    # has a longer cure. In focus, every route takes a W step of 8 to 11 ticks, so that the orders FIRST and BEGUN of
    # the wakeups step give different outputs in some workloads.
    base = spec_of(stations=(3, 1, 1), rule="PRIORITY", preempt=True, urgent="LOW", preempted_to="TAIL",
                   resume=False, wake_first=True, transfer=2, ties="CREATION",
                   features={"fixtures": FIXTURES, "fixtimeout": {"mode": "SCRAP", "order": "FIRST", "timeout": 8}})
    begun = base.with_param("fixtimeout", "order", "BEGUN")
    rnd = random.Random(3)
    gen = WorkloadGen(base, rnd, ("fixtimeout",))
    for _ in range(20):
        assert any(s[0] == "W" and 8 <= int(s[1:]) <= 11 for s in gen.route())
    differ = 0
    for _ in range(150):
        workload = generate_workload(base, rnd, ("fixtimeout",))
        differ += run_workload(base.to_dict(), workload) != run_workload(begun.to_dict(), workload)
    assert differ >= 2


def test_one_operator_never_stays_for_the_whole_operation():
    # One operator that stays with a job until it leaves the machine lets one job at a time be on a machine, so a
    # job whose tool is held could never start anyway, and BLOCK and SKIP of Tooling never differ. Neither the
    # sampled parameters nor a change of the count or of the mode lead to that combination.
    d = OperatorsDef()
    spec = spec_of()
    rnd = random.Random(0)
    for _ in range(300):
        p = d.sample_params(spec, rnd)
        assert (p["count"], p["mode"]) != (1, "WHOLE")
    for count in (1, 2, 3):
        for mode in ("LOAD", "WHOLE"):
            if (count, mode) == (1, "WHOLE"):
                continue
            p = {"count": count, "mode": mode, "load": 1, "pick": "LOWEST"}
            for _ in range(20):
                for change in d.param_changes(spec, p, rnd):
                    after = dict(p, **{change.key: change.value})
                    assert (after["count"], after["mode"]) != (1, "WHOLE")
