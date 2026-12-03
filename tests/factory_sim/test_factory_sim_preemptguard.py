"""Preemption guard: guarded jobs once processed long enough (LONG) or until then (SHORT), setup run steps that do not
count, a new count at every START, and the guard against a hot job's preemption, on hand-checked workloads."""

import random

from factory_sim_helpers import run, smoke, spec_of

from staminabench.benchmarks.factory_sim.changes import add_feature_step, apply_all, telling_workload
from staminabench.benchmarks.factory_sim.features import BY_NAME
from staminabench.benchmarks.factory_sim.sampling import sample_initial_spec


def test_long_guard_protects_a_job_processed_long_enough():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"preemptguard": {"guard": 2, "mode": "LONG"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=A4
        RELEASE at=1 name=bbb prio=5 route=A1
        RELEASE at=4 name=ccc prio=9 route=A1
    """)
    # At 1 aaa's run count is 1, so bbb preempts it. aaa starts again at 2 with a new count: 1 after tick 2, 2 after
    # tick 3. At 4 it is guarded, so ccc does not preempt it and waits until aaa finishes at 5.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "4 RELEASE ccc", "4 QUEUE ccc A",
        "5 FINISH aaa A1", "5 DONE aaa", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 5 4 1", "JOB bbb DONE 2 1 0", "JOB ccc DONE 6 1 1", "MACHINE A1 6 4",
    ]


def test_short_guard_and_setup_steps_that_do_not_count():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"setups": {"ticks": 1, "first": True},
                             "preemptguard": {"guard": 2, "mode": "SHORT"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=A3
        RELEASE at=2 name=bbb prio=5 route=A1
    """)
    # Tick 0 is a setup run step: aaa's run count stays 0, and it is 1 after tick 1. At 2 it is still guarded (1 is
    # less than 2), so bbb waits; after tick 2 the count is 2, and at 3 bbb preempts aaa, which has 1 tick left.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1",
        "2 RELEASE bbb", "2 QUEUE bbb A",
        "3 PREEMPT aaa A1", "3 QUEUE aaa A", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 1", "JOB bbb DONE 4 1 1", "MACHINE A1 4 3", "SETUPS A1 1 1",
    ]


def test_guard_holds_against_a_hot_job():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=1 name=bbb prio=5 route=A1 hot=1
    """
    hot = {"preempt": True, "victim": "URGENCY"}
    spec = spec_of(stations=(1,), rule="FIFO",
                   features={"hotlots": hot, "preemptguard": {"guard": 1, "mode": "LONG"}})
    # At 1 aaa's run count is 1, so it is guarded and the hot bbb does not preempt it.
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A",
        "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 1 2", "MACHINE A1 4 2",
    ]
    # With SHORT, aaa is guarded only while its count is below 1, so bbb preempts it at 1.
    spec = spec_of(stations=(1,), rule="FIFO",
                   features={"hotlots": hot, "preemptguard": {"guard": 1, "mode": "SHORT"}})
    assert run(spec, workload)[5:8] == ["1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START bbb A1"]


def witnessed_in_preempting_specs(n_specs: int = 10, seed: int = 0) -> dict:
    """How often the add step and each parameter change of preemptguard has a witness, by parameter key, in specs
    whose rule preempts: the feature is addable only then (its `available`)."""
    rnd = random.Random(seed)
    found = {}
    for _ in range(n_specs):
        spec = sample_initial_spec(rnd).set(rule="PRIORITY", preempt=True)
        after = apply_all(spec, [add_feature_step(spec, "preemptguard", rnd)])
        if telling_workload(after, spec, ("preemptguard",), rnd) is not None:
            found["add"] = found.get("add", 0) + 1
        for change in BY_NAME["preemptguard"].param_changes(after, after.params("preemptguard"), rnd):
            changed = after.with_param("preemptguard", change.key, change.value)
            if telling_workload(changed, after, ("preemptguard",), rnd) is not None:
                found[change.key] = found.get(change.key, 0) + 1
    return found


def test_preemptguard_smoke_and_witnesses():
    smoke(["preemptguard", "setups", "breakdowns", "shifts", "warmup", "speeds", "tooling", "eligibility", "recall",
           "hold", "hotlots"], n_specs=12, n_workloads=12, seed=7)
    found = witnessed_in_preempting_specs()
    assert found.get("add", 0) >= 7, found
    for key in ("guard", "mode"):
        assert found.get(key, 0) >= 7, (key, found)
