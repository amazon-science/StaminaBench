"""Hand-checked workloads where several features meet: the T step that a new route keeps or replaces in Tooling and
Rerouting, the run steps that count for an operator, the `only` key of Eligibility for children and replacements, the
steps that a held job has not taken yet when it gets a new route, the machines that hold no job for the kanban limit,
the head of the queue after an outsourced rework move in Inspection, the move of a held job that is unblocked, and the
rules of released jobs that a replacement does not follow. Each expected output is derived from the texts of the
sections named in the comments."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import describe_spec

TOOLING = {"blocked": "SKIP", "clean": 0}
HOLD = {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"}
SPLIT = {"queue": "TAIL", "prio": "SAME", "first": "JOB"}
REPLACE = {"route": "REST", "queue": "TAIL"}


def section(spec, title):
    text = describe_spec(spec)
    return text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]


def test_reroute_keeps_the_tool_step_before_the_replaced_operation():
    spec = spec_of(stations=(1, 1), preempt=False,
                   features={"tooling": TOOLING, "reroute": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=hh prio=1 route=A1,T1,B4
        RELEASE at=0 name=jj prio=1 route=A1,T1,B2
        REROUTE at=2 name=jj route=A2
    """)
    # hh ends A1 at 1 and starts B4 on B1 with tool 1, which it holds until it ends at 5. jj ends A1 at 2 and enters
    # the queue of B. The REROUTE command replaces its next operation B2: the step T1 before it stays (Rerouting,
    # Tooling), so the route is A1,T1,A2 and the new operation A2 needs tool 1. jj moves to A at once, but cannot
    # start on the idle A1 while hh holds tool 1: it starts at 5, when hh returns the tool, and ends at 7. Tool 1 has
    # 2 uses and is held in the run steps 1 to 4 (hh) and 5 to 6 (jj).
    assert out == [
        "0 RELEASE hh", "0 QUEUE hh A", "0 RELEASE jj", "0 QUEUE jj A", "0 START hh A1",
        "1 FINISH hh A1", "1 QUEUE hh B", "1 START jj A1", "1 START hh B1",
        "2 FINISH jj A1", "2 QUEUE jj B", "2 REROUTE jj", "2 QUEUE jj A",
        "5 FINISH hh B1", "5 DONE hh", "5 START jj A1",
        "7 FINISH jj A1", "7 DONE jj",
        "END 7", "JOB hh DONE 5 5 0", "JOB jj DONE 7 3 4", "MACHINE A1 4 3", "MACHINE B1 4 1",
        "TOOL 1 2 6", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_reroute_of_a_job_on_a_machine_replaces_the_tool_step_after_its_operation():
    spec = spec_of(stations=(1, 1, 1), preempt=False,
                   features={"tooling": TOOLING, "reroute": {"mode": "AFTER"}})
    assert "a step `T<k>` right after that operation is one of them" in section(spec, "Tooling")
    out = run(spec, """
        RELEASE at=0 name=jj prio=1 route=A2,T1,B2
        RELEASE at=0 name=hh prio=1 route=B1,T1,C4
        REROUTE at=1 name=jj route=B2
    """)
    # hh starts C4 with tool 1 at 1 and holds it until 5. jj is on A1 at 1, so the new route replaces every step
    # after its operation A2, T1 among them (Rerouting, Tooling): its route is A2,B2, and B2 needs no tool. jj ends
    # A2 at 2 and starts B2 on B1 at once, while hh still holds tool 1.
    assert out == [
        "0 RELEASE jj", "0 QUEUE jj A", "0 RELEASE hh", "0 QUEUE hh B", "0 START jj A1", "0 START hh B1",
        "1 FINISH hh B1", "1 QUEUE hh C", "1 REROUTE jj", "1 START hh C1",
        "2 FINISH jj A1", "2 QUEUE jj B", "2 START jj B1",
        "4 FINISH jj B1", "4 DONE jj",
        "5 FINISH hh C1", "5 DONE hh",
        "END 5", "JOB jj DONE 4 4 0", "JOB hh DONE 5 5 0", "MACHINE A1 2 1", "MACHINE B1 3 2", "MACHINE C1 4 1",
        "TOOL 1 1 4", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_a_replacement_needs_no_tool_for_the_operation_after_a_tool_step():
    spec = spec_of(stations=(1, 1, 1), preempt=False, features={
        "tooling": TOOLING, "cancel": {"mode": "NOW"}, "replace": REPLACE})
    text = section(spec, "Replacement")
    assert "when that step is `T<k>`, the first operation of the replacement needs no tool" in text
    out = run(spec, """
        RELEASE at=0 name=hh prio=1 route=A1,T1,C4
        RELEASE at=0 name=jj prio=1 route=A1,T1,B2
        CANCEL at=2 name=jj
    """)
    # hh holds tool 1 on C1 from 1 to 5. jj ends A1 at 2 and enters the queue of B; its operation B2 needs tool 1.
    # The CANCEL command ends it in the queue before the dispatch step: its replacement jjr gets the route B2, which
    # begins with that operation and not with the step T1 before it (Replacement), so B2 needs no tool, and jjr
    # starts on the idle B1 at once, while hh still holds tool 1.
    assert out == [
        "0 RELEASE hh", "0 QUEUE hh A", "0 RELEASE jj", "0 QUEUE jj A", "0 START hh A1",
        "1 FINISH hh A1", "1 QUEUE hh C", "1 START jj A1", "1 START hh C1",
        "2 FINISH jj A1", "2 QUEUE jj B", "2 CANCELLED jj", "2 REPLACE jj jjr", "2 QUEUE jjr B", "2 START jjr B1",
        "4 FINISH jjr B1", "4 DONE jjr",
        "5 FINISH hh C1", "5 DONE hh",
        "END 5", "JOB hh DONE 5 5 0", "JOB jj CANCELLED 2 1 1", "JOB jjr DONE 4 2 0", "MACHINE A1 2 2",
        "MACHINE B1 2 1", "MACHINE C1 4 1", "TOOL 1 1 4", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_the_operator_stays_through_the_warmup_run_steps():
    spec = spec_of(stations=(1, 1), preempt=False, features={
        "operators": {"count": 1, "mode": "LOAD", "load": 1, "pick": "LOWEST"},
        "warmup": {"idle": 3, "ticks": 1, "cold": False, "with_setup": "SKIP"}})
    assert "a run step in which its machine warms up (see Warmup), does not count" in section(spec, "Operators")
    out = run(spec, """
        RELEASE at=3 name=aa prio=1 route=A2
        RELEASE at=3 name=bb prio=1 route=B1
    """)
    # aa starts on A1 at 3, idle since 0, so the machine warms up in the run step of 3, and takes the only operator.
    # The warmup run step does not count (Operators): the operator stays for the first run step in which aa is
    # processed, that of 4, and is free at the end of it. bb, which needs an operator, starts at 5; B1 has been idle
    # for 5 ticks and warms up too. The operator is with a job in the run steps 3 to 6.
    assert out == [
        "3 RELEASE aa", "3 QUEUE aa A", "3 RELEASE bb", "3 QUEUE bb B", "3 START aa A1", "3 WARMUP A1",
        "5 START bb B1", "5 WARMUP B1",
        "6 FINISH aa A1", "6 DONE aa",
        "7 FINISH bb B1", "7 DONE bb",
        "END 7", "JOB aa DONE 6 2 0", "JOB bb DONE 7 1 2", "MACHINE A1 2 1", "MACHINE B1 1 1",
        "OPERATOR 1 2 4", "WARMUPS A1 1", "WARMUPS B1 1",
    ]


def test_the_operator_stays_while_the_machine_is_down():
    spec = spec_of(stations=(1, 1), preempt=False, features={
        "operators": {"count": 1, "mode": "LOAD", "load": 2, "pick": "LOWEST"}, "breakdowns": {"mode": "STAY"}})
    assert "a run step in which its machine is down (see Breakdowns)" in section(spec, "Operators")
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2
        RELEASE at=0 name=bb prio=1 route=B1
        DOWN at=1 machine=A1
        UP at=3 machine=A1
    """)
    # aa takes the operator at 0 and is processed in the run step of 0. A1 is down in the run steps of 1 and 2, in
    # which aa stays on it without being processed: they do not count, so the second run step in which aa is
    # processed is that of 3, at whose end the operator is free. bb starts at 4.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1",
        "1 DOWN A1", "3 UP A1",
        "4 FINISH aa A1", "4 DONE aa", "4 START bb B1",
        "5 FINISH bb B1", "5 DONE bb",
        "END 5", "JOB aa DONE 4 2 0", "JOB bb DONE 5 1 4", "MACHINE A1 2 1", "MACHINE B1 1 1",
        "OPERATOR 1 2 5", "DOWNTIME A1 1 2", "DOWNTIME B1 0 0",
    ]


def test_a_child_is_not_restricted_by_the_only_key_of_its_job():
    spec = spec_of(stations=(2, 1), preempt=False, features={
        "split": SPLIT, "eligibility": {"missing": "ANY"}})
    assert "It is not restricted to the machines of a number (see Eligibility)" in section(spec, "Splitting")
    assert "a child of an S step (see Splitting) is not restricted" in section(spec, "Eligibility")
    out = run(spec, """
        RELEASE at=0 name=kk prio=1 route=B1,S2,A3 only=2
    """)
    # kk can start on B1, as B has no machine 2 (ANY). At its S step at 1 it creates kk.1, and both lots enter the
    # queue of A. kk can start only on A2; its child is not restricted (Splitting, Eligibility), so it starts on A1,
    # the first idle machine, at once.
    assert out == [
        "0 RELEASE kk", "0 QUEUE kk B", "0 START kk B1",
        "1 FINISH kk B1", "1 SPLIT kk kk.1", "1 QUEUE kk A", "1 QUEUE kk.1 A", "1 START kk A2", "1 START kk.1 A1",
        "4 FINISH kk.1 A1", "4 DONE kk.1", "4 FINISH kk A2", "4 DONE kk",
        "END 4", "JOB kk DONE 4 4 0", "JOB kk.1 DONE 4 3 0", "MACHINE A1 3 1", "MACHINE A2 3 1", "MACHINE B1 1 1",
    ]


def test_a_replacement_is_not_restricted_by_the_only_key_of_its_job():
    spec = spec_of(stations=(2, 1), preempt=False, features={
        "eligibility": {"missing": "ANY"}, "cancel": {"mode": "NOW"}, "replace": REPLACE})
    assert "It is not restricted to the machines of a number (see Eligibility)" in section(spec, "Replacement")
    out = run(spec, """
        RELEASE at=0 name=zz prio=1 route=A5 only=2
        RELEASE at=0 name=kk prio=1 route=A3 only=2
        CANCEL at=1 name=kk
    """)
    # zz starts on A2; kk, restricted to A2 too, stays in the queue although A1 is idle. The CANCEL command ends it
    # at 1, and its replacement kkr is not restricted (Replacement): it starts on A1 at once.
    assert out == [
        "0 RELEASE zz", "0 QUEUE zz A", "0 RELEASE kk", "0 QUEUE kk A", "0 START zz A2",
        "1 CANCELLED kk", "1 REPLACE kk kkr", "1 QUEUE kkr A", "1 START kkr A1",
        "4 FINISH kkr A1", "4 DONE kkr",
        "5 FINISH zz A2", "5 DONE zz",
        "END 5", "JOB zz DONE 5 5 0", "JOB kk CANCELLED 1 0 1", "JOB kkr DONE 4 3 0", "MACHINE A1 3 1",
        "MACHINE A2 5 1", "MACHINE B1 0 0",
    ]


def test_reroute_of_a_held_job_that_ended_an_operation_keeps_the_step_after_it():
    spec = spec_of(stations=(1, 1, 1), preempt=False, features={"hold": HOLD, "reroute": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=pp prio=1 route=A2,W2,B1
        HOLD at=1 name=pp
        REROUTE at=3 name=pp route=C1
        FREE at=4 name=pp
    """)
    # pp is held on A1 and ends A2 at 2: it enters the state HELD instead of going on, so it has not taken W2. The
    # REROUTE command replaces its next operation B1 and every step after it; W2 comes before that operation and
    # stays (Rerouting), so the route is A2,W2,C1. When pp is freed at 4, it goes on with its route: it cures until 6
    # and then moves to C.
    assert out == [
        "0 RELEASE pp", "0 QUEUE pp A", "0 START pp A1",
        "1 HELD pp",
        "2 FINISH pp A1",
        "3 REROUTE pp",
        "4 FREED pp", "4 WAIT pp CURE",
        "6 WAKE pp", "6 QUEUE pp C", "6 START pp C1",
        "7 FINISH pp C1", "7 DONE pp",
        "END 7", "JOB pp DONE 7 3 0", "MACHINE A1 2 1", "MACHINE B1 0 0", "MACHINE C1 1 1",
    ]


def test_kanban_counts_a_down_machine_as_a_machine_that_holds_no_job():
    spec = spec_of(stations=(1, 1), preempt=False, features={
        "breakdowns": {"mode": "HEAD"}, "kanban": {"cards": 1, "count": "QUEUE"}})
    assert "a machine that holds no job lets the job start also when it is down" in section(spec, "Kanban")
    out = run(spec, """
        RELEASE at=0 name=bb prio=1 route=B2
        DOWN at=0 machine=B1
        RELEASE at=0 name=aa prio=1 route=A1,B1
        UP at=2 machine=B1
    """)
    # At 0 the queue of B holds bb, as B1 is down, so it holds 1 job, not fewer than 1. But B1 holds no job, and a
    # machine that holds no job lets aa start, also when it is down (Kanban): aa starts A1 at 0. It then waits at B
    # behind bb until B1 is up again.
    assert out == [
        "0 RELEASE bb", "0 QUEUE bb B", "0 DOWN B1", "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 FINISH aa A1", "1 QUEUE aa B",
        "2 UP B1", "2 START bb B1",
        "4 FINISH bb B1", "4 DONE bb", "4 START aa B1",
        "5 FINISH aa B1", "5 DONE aa",
        "END 5", "JOB bb DONE 4 2 2", "JOB aa DONE 5 2 3", "MACHINE A1 1 1", "MACHINE B1 3 2",
        "DOWNTIME A1 0 0", "DOWNTIME B1 1 2",
    ]


def test_a_job_whose_rework_move_is_outsourced_goes_to_the_head_of_its_next_queue():
    spec = spec_of(stations=(1, 1), preempt=False, features={
        "inspection": {"every": 2, "retries": 2, "counter": "FACTORY", "rework": "HEAD"},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"}})
    assert "also when its move back to the operation is outsourced" in section(spec, "Inspection")
    out = run(spec, """
        RELEASE at=0 name=pp prio=1 route=B1,Q,B1
        RELEASE at=0 name=ff prio=1 route=A2,Q,B1
        RELEASE at=1 name=xa prio=1 route=A3
        RELEASE at=1 name=xb prio=1 route=A3
        RELEASE at=3 name=yy prio=1 route=B4
        RELEASE at=4 name=zz prio=1 route=B1
    """)
    # pp passes the first inspection of the factory at 1. ff ends A2 at 2 and fails the second one; it goes back to
    # A2, but the queue of A holds xa and xb, so A outsources it until 2 + 2 + 1 = 5. At 5 its operation ends, it
    # passes its new inspection (the third) and moves to B. Its move back after the failure entered no queue, so the
    # queue of B is its first queue after the FAIL, and it goes to its head, before zz (Inspection, Queues): it starts
    # on B1 when yy ends at 7, before zz.
    assert out == [
        "0 RELEASE pp", "0 QUEUE pp B", "0 RELEASE ff", "0 QUEUE ff A", "0 START ff A1", "0 START pp B1",
        "1 FINISH pp B1", "1 PASS pp", "1 QUEUE pp B", "1 RELEASE xa", "1 QUEUE xa A", "1 RELEASE xb",
        "1 QUEUE xb A", "1 START pp B1",
        "2 FINISH ff A1", "2 FAIL ff", "2 OUTSOURCE ff A", "2 WAIT ff OUTSOURCED", "2 FINISH pp B1", "2 DONE pp",
        "2 START xa A1",
        "3 RELEASE yy", "3 QUEUE yy B", "3 START yy B1",
        "4 RELEASE zz", "4 QUEUE zz B",
        "5 FINISH xa A1", "5 DONE xa", "5 WAKE ff", "5 PASS ff", "5 QUEUE ff B", "5 START xb A1",
        "7 FINISH yy B1", "7 DONE yy", "7 START ff B1",
        "8 FINISH xb A1", "8 DONE xb", "8 FINISH ff B1", "8 DONE ff", "8 START zz B1",
        "9 FINISH zz B1", "9 DONE zz",
        "END 9", "JOB pp DONE 2 2 0 0 0", "JOB ff DONE 8 3 2 1 1", "JOB xa DONE 5 3 1 0 0",
        "JOB xb DONE 8 3 4 0 0", "JOB yy DONE 7 4 0 0 0", "JOB zz DONE 9 1 4 0 0", "MACHINE A1 8 3",
        "MACHINE B1 8 5",
    ]


def test_a_held_job_that_is_unblocked_begins_its_move_and_enters_the_state_held_when_it_ends():
    spec = spec_of(stations=(1, 1), preempt=False, transfer=1, features={
        "hold": HOLD, "buffers": {"caps": [1, 1], "order": "FIFO"}})
    assert "When the move of a held job that is unblocked takes time" in section(spec, "Hold")
    out = run(spec, """
        RELEASE at=0 name=mm prio=1 route=A1,B1
        RELEASE at=0 name=bo prio=1 route=B3
        RELEASE at=0 name=bt prio=1 route=B1
        HOLD at=1 name=mm
        FREE at=6 name=mm
    """)
    # bt is blocked for B at 0, as bo fills its queue. mm ends A1 at 1 and is blocked for B too, as bt is blocked for
    # it; it holds A1 and is held at 1 in the state BLOCKED. bt is unblocked at 1 and starts at 3. When bt has left
    # the queue at 3 and ended at 4, mm is unblocked: it moves on as any other job does, so it begins its move of
    # 1 tick (Hold), and as its wait for the move ends at 5 while it is held, it enters the state HELD. Freed at 6,
    # it enters the queue of B.
    assert out == [
        "0 RELEASE mm", "0 QUEUE mm A", "0 RELEASE bo", "0 QUEUE bo B", "0 RELEASE bt", "0 BLOCKED bt B",
        "0 START mm A1", "0 START bo B1",
        "1 FINISH mm A1", "1 BLOCKED mm B", "1 HELD mm", "1 UNBLOCKED bt", "1 QUEUE bt B",
        "3 FINISH bo B1", "3 DONE bo", "3 START bt B1",
        "4 FINISH bt B1", "4 DONE bt", "4 UNBLOCKED mm", "4 WAIT mm MOVE",
        "6 FREED mm", "6 QUEUE mm B", "6 START mm B1",
        "7 FINISH mm B1", "7 DONE mm",
        "END 7", "JOB mm DONE 7 2 0 3", "JOB bo DONE 3 3 0 0", "JOB bt DONE 4 1 2 1", "MACHINE A1 1 1",
        "MACHINE B1 5 3", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_a_replacement_is_never_deferred():
    spec = spec_of(stations=(1, 1), preempt=False, features={
        "cancel": {"mode": "NOW"}, "replace": REPLACE, "cadence": {"period": 5, "pick": "FIFO", "point": "COMMANDS"}})
    assert "it is never deferred (see Cadence)" in section(spec, "Replacement")
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A5
        CANCEL at=2 name=aa
    """)
    # aa is created at 0, a multiple of 5, so it moves at once. Its replacement, created at 2, is not a job that a
    # RELEASE command creates, so it is not deferred (Replacement, Cadence): it enters the queue of A at once.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "2 CANCELLED aa", "2 REPLACE aa aar", "2 QUEUE aar A", "2 START aar A1",
        "7 FINISH aar A1", "7 DONE aar",
        "END 7", "JOB aa CANCELLED 2 2 0", "JOB aar DONE 7 5 0", "MACHINE A1 7 2",
        "MACHINE B1 0 0",
    ]


def test_inspection_rework_names_the_alternate_and_the_rules_of_other_features_for_new_jobs():
    spec = spec_of(stations=(1, 1, 1), features={
        "inspection": {"every": 2, "retries": 1, "counter": "FACTORY", "rework": "HEAD"},
        "alternates": {"alt": ["B", "C", "A"], "extra": False}, "split": dict(SPLIT, queue="HEAD"),
        "replace": dict(REPLACE, queue="HEAD"), "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"},
        "cancel": {"mode": "NOW"}, "promote": {"scope": "START", "mode": "SET"},
        "cureboost": {"levels": 1, "waits": "CURE", "until": "START"}})
    assert "it moves back to that alternate, not to the station that the step of the operation names" in section(
        spec, "Inspection")
    assert "for a later operation after its first operation was outsourced" in section(spec, "Splitting")
    assert "for a later operation." in section(spec, "Replacement")
    assert "is not a replacement, so that it is replaced like any other job" in section(spec, "Replacement")
    assert "are not promoted when they are created" in section(spec, "Promotion")
    assert "nor a replacement (see Replacement) is boosted when it is created" in section(spec, "Cure boost")
