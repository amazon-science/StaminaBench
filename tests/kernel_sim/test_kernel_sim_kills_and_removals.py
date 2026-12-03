"""Tests of kills that end a wait or come in a clean-up, of the CPU that a process left last, of the time slice of a
forked child, of the turns that remove features, and of the feature tests, which are spread over the features that are
on."""

import random

from kernel_sim_helpers import run, spec_of, with_features

from staminabench.benchmarks.kernel_sim.changes import (REMOVALS_FROM, REMOVALS_PER_TURN, TurnChange, describe_turn,
                                                        remove_feature_step, removable, sample_changes,
                                                        telling_workload)
from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.engine import run_workload
from staminabench.benchmarks.kernel_sim.features import BY_NAME, DEFS, active, all_policies
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec
from staminabench.benchmarks.kernel_sim.sessions import generate_workload
from staminabench.benchmarks.kernel_sim.test_gen import FEATURE_TESTS, N_RANDOM, build_test_cases

SUBJECT_EVENTS = {"WAKE", "DISPATCH", "BLOCK", "EXPIRE", "PREEMPT", "SWITCH"}


def test_a_process_killed_in_the_wakeup_step_does_not_wake():
    # par and par.1 block on I4 in the completion step of tick 2, par first (CPU 0), so both waits end at tick 6,
    # par's first. The KILL at 3 finds par BLOCKED: its kill is pending. At 6 par is killed instead of waking, and
    # its clean-up kills its live child par.1 (Orphans, KILL). par.1 has terminated, so its wait no longer ends and
    # it never wakes: "A terminated process never runs again and never enters the ready queue" (Processes).
    spec = spec_of(cpus=2, policy="FCFS", features={"fork": {"child_prio": "SAME", "child_queue": "TAIL"},
                                                    "kill": {"blocked": "ON_WAKE"}, "orphans": {"mode": "KILL"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,I4,C1
        KILL at=3 name=par
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 DISPATCH par.1 1",
        "2 BLOCK par IO", "2 BLOCK par.1 IO",
        "3 KILL_PENDING par",
        "6 KILLED par", "6 KILLED par.1",
        "END 7", "PROC par KILLED 6 2 0 -", "PROC par.1 KILLED 6 1 0 par", "CPU 0 2 1", "CPU 1 1 1",
    ]


def test_a_held_process_killed_in_a_nested_clean_up_is_not_admitted():
    # Limit 1: par is admitted; its child par.1 (tick 1) and que are held, in this order. par blocks on W (tick 2),
    # and the KILL at 3 is pending. The KILL at 4 kills the held par.1 at once. Its clean-up ends the wait of par,
    # which is killed instead of waking, and par's clean-up admits the held processes: par.1 has left the hold queue
    # when it was killed, so que is admitted, not par.1.
    spec = spec_of(cpus=1, policy="FCFS", features={
        "fork": {"child_prio": "SAME", "child_queue": "TAIL"}, "wait": {"scope": "CHILDREN", "wait_for": "ALL"},
        "kill": {"blocked": "ON_WAKE"}, "maxprocs": {"limit": 1, "pick": "FIFO"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,W,C1
        SPAWN at=1 name=que prio=5 prog=C2
        KILL at=3 name=par
        KILL at=4 name=par.1
    """)
    assert out[:14] == [
        "0 ARRIVE par", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 HOLD par.1", "1 ARRIVE que", "1 HOLD que",
        "2 BLOCK par WAIT",
        "3 KILL_PENDING par",
        "4 KILLED par.1", "4 KILLED par", "4 ADMIT que", "4 DISPATCH que 0",
        "6 EXIT que", "END 6",
    ]
    assert "A held process that is killed leaves the hold queue at once" in describe_spec(spec)


def test_a_process_killed_by_a_clean_up_that_its_instruction_causes_stops_at_once():
    # RR, slice 1. par.1 takes semaphore 1 (tick 2), so par blocks on its P1; EXEC gives par.1 the program C2,V1,C3,
    # and the KILL at 3 is pending. At tick 4 par.1's V1 hands the unit to par, whose wait ends: par is killed
    # instead of waking, and its clean-up kills its child par.1 (Orphans) during par.1's own instruction. par.1 has
    # terminated, so it does not go on, and it does not expire although it has run its whole time slice.
    spec = spec_of(cpus=2, policy="RR", slice_=1, features={
        "semaphore": {"counts": (1, 1, 1), "wake": "FIFO", "undo": False},
        "fork": {"child_prio": "SAME", "child_queue": "TAIL"}, "kill": {"blocked": "ON_WAKE"},
        "exec": {"requeue": "STAY"}, "orphans": {"mode": "KILL"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,P1,C1,P1,C1
        EXEC at=2 name=par.1 prog=C2,V1,C3
        KILL at=3 name=par
    """)
    assert out[:19] == [
        "0 ARRIVE par", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 EXPIRE par", "1 DISPATCH par.1 0", "1 DISPATCH par 1",
        "2 SEM_DOWN par.1 1", "2 EXPIRE par.1", "2 BLOCK par SEM", "2 EXEC par.1", "2 DISPATCH par.1 0",
        "3 EXPIRE par.1", "3 KILL_PENDING par", "3 DISPATCH par.1 0",
        "4 SEM_UP par.1 1", "4 SEM_DOWN par 1", "4 KILLED par", "4 KILLED par.1",
        "END 4",
    ]


def test_no_terminated_process_is_the_subject_of_an_event():
    """Random specs with most features on: after its EXIT or KILLED event, a process never wakes, is dispatched,
    blocks, expires, is preempted or switches."""
    rnd = random.Random(31)
    for _ in range(12):
        spec = sample_initial_spec(rnd)
        names = [d.NAME for d in DEFS if rnd.random() < 0.8]
        spec = with_features(spec, names, rnd)
        spec = spec.set(policy=rnd.choice(all_policies(spec)))
        on = [d.NAME for d, _ in active(spec)]
        for _ in range(25):
            focus = (rnd.choice(on),) if on else ()
            done = set()
            for line in run_workload(spec.to_dict(), generate_workload(spec, rnd, focus)):
                parts = line.split()
                if not parts[0].isdigit() or len(parts) < 3:
                    continue
                if parts[1] in SUBJECT_EVENTS:
                    assert parts[2] not in done, line
                if parts[1] in ("EXIT", "KILLED"):
                    done.add(parts[2])


def test_the_cpu_a_process_last_ran_on_counts_a_cpu_it_left_without_running():
    # Tick 2: ccc is the only ready process that can run on the idle CPU 1, so it is dispatched there. Then bbb
    # (priority 9, CPU 0 only) preempts aaa on CPU 0, and aaa (3) preempts ccc (2) on CPU 1. ccc ran no tick on
    # CPU 1, but CPU 1 is the CPU it left last, so at tick 3, when bbb and aaa exit and both CPUs are idle, ccc
    # runs on CPU 1, not on the lowest-numbered CPU 0.
    spec = spec_of(cpus=2, policy="PRIORITY", preempt=True, urgent="HIGH", cpu_pick="LAST",
                   features={"affinity": {"child": "SAME", "fallback": "WAIT", "running": "MOVE"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=3 prog=C3
        SPAWN at=2 name=bbb prio=9 prog=C1 cpus=0
        SPAWN at=2 name=ccc prio=2 prog=C2
    """)
    assert out[:12] == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "2 ARRIVE bbb", "2 ARRIVE ccc", "2 DISPATCH ccc 1",
        "2 PREEMPT aaa", "2 DISPATCH bbb 0", "2 PREEMPT ccc", "2 DISPATCH aaa 1",
        "3 EXIT bbb", "3 EXIT aaa", "3 DISPATCH ccc 1",
    ]
    assert "also when it left it before it ran a tick there" in describe_spec(spec)


def test_a_blocked_child_keeps_its_share_until_its_second_time_slice():
    # RR, slice 4. At tick 1 par has run 1 tick of its slice and forks par.1: r = 3, share ⌈3/2⌉ = 2. par.1 runs
    # 1 tick of its first slice (tick 2) and blocks. Until the dispatch at which it starts its second time slice
    # (tick 7), the length of its time slice is the share, 2, also while BLOCKED (tick 3) and READY (tick 5).
    # From tick 7 its slice has the usual length, 4.
    spec = spec_of(cpus=1, policy="RR", slice_=4, features={
        "fork": {"child_prio": "SAME", "child_queue": "TAIL"}, "forkslice": {"divisor": 2, "pays": False},
        "ps": {"order": "CREATION", "when": "COMMAND"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,I2,C3
        PS at=3
        PS at=5
        PS at=8
    """)
    assert [line for line in out if " PS " in line] == [
        "3 PS par BLOCKED 5 5 0 4", "3 PS par.1 BLOCKED 5 5 0 2",
        "5 PS par RUNNING 5 5 1 4", "5 PS par.1 READY 5 5 0 2",
        "8 PS par.1 RUNNING 5 5 1 4",
    ]
    text = describe_spec(spec)
    assert "also in the time after the child blocked, expired or left its CPU" in text
    assert "until the dispatch at which the child starts its second time slice" in text


def test_removable_features_and_the_removal_step():
    rnd = random.Random(3)
    spec = with_features(spec_of(cpus=2, policy="RR"), ["forkslice", "mlfq", "aging"], rnd)
    names = removable(spec)
    assert "fork" not in names  # forkslice requires it
    assert {"forkslice", "mlfq", "aging"} <= set(names)
    spec = spec.set(policy="MLFQ")
    step = remove_feature_step(spec, "mlfq")
    after = step.patch(spec)
    assert not after.has("mlfq") and after.policy == "RR"
    assert set(step.entities) == {"mlfq", "policy"}
    assert "MLFQ" not in all_policies(after)
    plain = remove_feature_step(spec, "aging")
    assert plain.entities == ("aging",) and not plain.patch(spec).has("aging")


def test_a_removal_turn_names_the_removed_sections():
    rnd = random.Random(4)
    before = with_features(spec_of(cpus=2, policy="PRIORITY"), ["aging", "stats"], rnd)
    step = remove_feature_step(before, "aging")
    turn = TurnChange(before=before, steps=[step], after=step.patch(before))
    witness = telling_workload(turn.after, before, step.focus, random.Random(0))
    assert witness is not None
    turn.witnesses.append(witness)
    turn.sections.append(["Processes"])
    message = describe_turn(turn)
    title = BY_NAME["aging"].TITLE
    assert f"The section {title} is removed from the specification, with all its rules." in message
    assert f"## {title}" not in message


def test_removals_start_at_their_turn():
    """A spec with every feature on: no turn before REMOVALS_FROM removes a feature; a later turn removes
    REMOVALS_PER_TURN features, and they can be added again: the next turn adds back those that a workload shows, and
    removes others, never one that a feature it adds requires."""
    rnd = random.Random(8)
    spec = sample_initial_spec(rnd).set(cpus=2)
    spec = with_features(spec, [d.NAME for d in DEFS if d.available(spec)], rnd)
    spec = with_features(spec, [d.NAME for d in DEFS if d.available(spec)], rnd)
    early = sample_changes(rnd, spec.set(turn=REMOVALS_FROM - 2), 10)
    assert not [s for s in early.steps if s.kind == "remove_feature"] and early.after.turn == REMOVALS_FROM - 1
    turn = sample_changes(rnd, spec.set(turn=REMOVALS_FROM - 1), 10)
    removed = [s for s in turn.steps if s.kind == "remove_feature"]
    assert len(removed) == REMOVALS_PER_TURN
    assert not [s for s in turn.steps if s.kind == "add_feature"]
    gone = [n for n, _ in turn.before.features if not turn.after.has(n)]
    assert all(BY_NAME[name].available(turn.after) for name in gone)
    following = sample_changes(rnd, turn.after, 10)
    added = [s.focus[0] for s in following.steps if s.kind == "add_feature"]
    assert set(gone) & set(added)
    assert len([s for s in following.steps if s.kind == "remove_feature"]) == REMOVALS_PER_TURN
    for d, _ in active(following.after):
        assert all(following.after.has(r) for r in d.REQUIRES)


def test_feature_tests_are_spread_over_the_features():
    rnd = random.Random(2)
    spec = with_features(spec_of(cpus=2, policy="RR"), ["aging", "stats", "sleep"], rnd)
    names = [c.name for c in build_test_cases(spec, scenario_id=0, turn=1)]
    per = -(-FEATURE_TESTS // 3)
    assert len([n for n in names if n.startswith("random_")]) == N_RANDOM
    for feature in ("aging", "stats", "sleep"):
        assert len([n for n in names if n == f"feature_{feature}" or n.startswith(f"feature_{feature}_")]) == per
    assert len(names) == len(set(names))
