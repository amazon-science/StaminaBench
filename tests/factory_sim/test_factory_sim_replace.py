"""Replacement of scrapped and cancelled jobs on hand-checked workloads."""

import random

from factory_sim_helpers import run, smoke, spec_of, with_features

from staminabench.benchmarks.factory_sim.changes import add_feature_step, apply_all, param_steps, telling_workload
from staminabench.benchmarks.factory_sim.features import BY_NAME
from staminabench.benchmarks.factory_sim.sampling import sample_initial_spec

INSPECTION = {"every": 2, "retries": 1, "counter": "FACTORY", "rework": "TAIL"}


def replace(route="REST", queue="TAIL"):
    return {"route": route, "queue": queue}


def test_cancel_of_a_waiting_job_and_of_a_replaced_job():
    spec = spec_of(stations=(1, 1), wake_first=False,
                   features={"replace": replace(), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W1,A2,B1
        RELEASE at=0 name=bbb prio=5 route=A2
        CANCEL at=2 name=aaa
        CANCEL at=3 name=aaa
    """)
    # aaa cures from 1 to 2. The commands come before the wakeups, so the CANCEL at 2 finds it waiting: it is
    # cancelled and replaced at once. A waiting job's next operation is the first one after the steps it took (A1,
    # W1), so aaar gets A2,B1 and, as a new job, enters A's queue at once. The second CANCEL finds aaa terminated: it
    # fails, and aaar is untouched.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 CANCELLED aaa", "2 REPLACE aaa aaar", "2 QUEUE aaar A",
        "3 FINISH bbb A1", "3 DONE bbb", "3 CANCEL_FAILED aaa", "3 START aaar A1",
        "5 FINISH aaar A1", "5 QUEUE aaar B", "5 START aaar B1",
        "6 FINISH aaar B1", "6 DONE aaar",
        "END 6", "JOB aaa CANCELLED 2 1 0", "JOB bbb DONE 3 2 1", "JOB aaar DONE 6 3 1",
        "MACHINE A1 5 3", "MACHINE B1 1 1",
    ]


def test_pending_cancel_redoes_the_ended_operation_and_head_entry():
    spec = spec_of(stations=(1, 1), features={"replace": replace(queue="HEAD"), "cancel": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,A2,B1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        CANCEL at=1 name=bbb
        CANCEL at=4 name=aaa
    """)
    # bbb is queued at 1, so it is cancelled at once; bbbr (route A1) enters A's queue at its head, ahead of ccc and
    # aaa, and starts. aaa starts A2 at 3; its cancel at 4 is pending, and it is cancelled after its FINISH at 5. Its
    # next operation is then the one it was on the machine for, A2, although it ended it: aaar gets A2,B1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 CANCELLED bbb", "1 REPLACE bbb bbbr", "1 QUEUE bbbr A",
        "1 START bbbr A1",
        "2 FINISH bbbr A1", "2 DONE bbbr", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START aaa A1",
        "4 CANCEL_PENDING aaa",
        "5 FINISH aaa A1", "5 CANCELLED aaa", "5 REPLACE aaa aaar", "5 QUEUE aaar A", "5 START aaar A1",
        "7 FINISH aaar A1", "7 QUEUE aaar B", "7 START aaar B1",
        "8 FINISH aaar B1", "8 DONE aaar",
        "END 8", "JOB aaa CANCELLED 5 3 2", "JOB bbb CANCELLED 1 0 1", "JOB ccc DONE 3 1 2", "JOB bbbr DONE 2 1 0",
        "JOB aaar DONE 8 3 0", "MACHINE A1 7 5", "MACHINE B1 1 1",
    ]


def test_pending_cancel_on_the_last_operation():
    spec = spec_of(stations=(1,), features={"replace": replace(), "cancel": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=A2
        CANCEL at=1 name=aaa
    """)
    # aaa ends its last operation at 2 with its cancel pending: it is cancelled instead of finishing its route, and
    # aaar redoes A2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "1 CANCEL_PENDING aaa",
        "2 FINISH aaa A1", "2 CANCELLED aaa", "2 REPLACE aaa aaar", "2 QUEUE aaar A", "2 START aaar A1",
        "4 FINISH aaar A1", "4 DONE aaar",
        "END 4", "JOB aaa CANCELLED 2 2 0", "JOB aaar DONE 4 2 0", "MACHINE A1 4 2",
    ]


SCRAP_WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A1,Q,C1
    RELEASE at=0 name=bbb prio=5 route=B1,Q,A1
    RELEASE at=0 name=ccc prio=5 route=C1,Q,B2
"""
# Every second inspection of the factory fails. At 1, in machine order, aaa is inspection 1 (pass), bbb 2 (its first
# fail: back to B1, at the tail of B's queue) and ccc 3 (pass, it queues at B behind bbb). At 2 bbb is inspection 4:
# its second fail, more than once, so it is scrapped and replaced in its clean-up, before A1 and C1 are handled.
SCRAP_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc C",
    "0 START aaa A1", "0 START bbb B1", "0 START ccc C1",
    "1 FINISH aaa A1", "1 PASS aaa", "1 QUEUE aaa C", "1 FINISH bbb B1", "1 FAIL bbb", "1 QUEUE bbb B",
    "1 FINISH ccc C1", "1 PASS ccc", "1 QUEUE ccc B", "1 START bbb B1", "1 START aaa C1",
    "2 FINISH bbb B1", "2 FAIL bbb", "2 SCRAPPED bbb", "2 REPLACE bbb bbbr",
]


def test_scrapped_at_inspection_rest_of_route():
    spec = spec_of(stations=(1, 1, 1), features={"inspection": INSPECTION, "replace": replace()})
    out = run(spec, SCRAP_WORKLOAD)
    # bbb took its Q step, so its next operation is the one after Q: bbbr gets A1 and starts it at once.
    assert out == SCRAP_EVENTS + [
        "2 QUEUE bbbr A", "2 FINISH aaa C1", "2 DONE aaa", "2 START bbbr A1", "2 START ccc B1",
        "3 FINISH bbbr A1", "3 DONE bbbr",
        "4 FINISH ccc B1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0 0", "JOB bbb SCRAPPED 2 2 0 2", "JOB ccc DONE 4 3 1 0", "JOB bbbr DONE 3 1 0 0",
        "MACHINE A1 2 2", "MACHINE B1 4 3", "MACHINE C1 2 2",
    ]


def test_scrapped_at_inspection_whole_route_at_the_head():
    spec = spec_of(stations=(1, 1, 1), features={"inspection": INSPECTION, "replace": replace("WHOLE", "HEAD")})
    out = run(spec, SCRAP_WORKLOAD)
    # bbbr gets B1,Q,A1 and enters B's queue at its head, ahead of ccc, so it starts B1 at 2. Its inspection at 3 is
    # the fifth of the factory and passes; ccc starts B1 when bbbr leaves it. bbbr's fails start from 0.
    assert out == SCRAP_EVENTS + [
        "2 QUEUE bbbr B", "2 FINISH aaa C1", "2 DONE aaa", "2 START bbbr B1",
        "3 FINISH bbbr B1", "3 PASS bbbr", "3 QUEUE bbbr A", "3 START bbbr A1", "3 START ccc B1",
        "4 FINISH bbbr A1", "4 DONE bbbr",
        "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 2 2 0 0", "JOB bbb SCRAPPED 2 2 0 2", "JOB ccc DONE 5 3 2 0", "JOB bbbr DONE 4 2 0 0",
        "MACHINE A1 2 2", "MACHINE B1 5 4", "MACHINE C1 2 2",
    ]


def test_fixtures_return_before_the_replacement_is_created():
    spec = spec_of(stations=(1, 1), features={"fixtures": {"counts": [1, 1], "handoff": "FIFO"},
                                               "replace": replace(), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,B3,R1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,F1,B1
        CANCEL at=3 name=aaa
    """)
    # aaa holds fixture 1 and bbb waits for it when aaa is cancelled on B1 at 3. The clean-up returns the fixture
    # first: bbb takes it, wakes and queues at B; then aaar is created with the rest of aaa's route from the
    # operation it was on (B3,R1,A1) and queues behind bbb. aaar holds no fixture, so its R1 does nothing.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH bbb A1", "2 WAIT bbb FIXTURE",
        "3 CANCELLED aaa", "3 RETURN aaa 1", "3 TAKE bbb 1", "3 WAKE bbb", "3 QUEUE bbb B", "3 REPLACE aaa aaar",
        "3 QUEUE aaar B", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb", "4 RETURN bbb 1", "4 START aaar B1",
        "7 FINISH aaar B1", "7 QUEUE aaar A", "7 START aaar A1",
        "8 FINISH aaar A1", "8 DONE aaar",
        "END 8", "JOB aaa CANCELLED 3 3 0", "JOB bbb DONE 4 2 1", "JOB aaar DONE 8 4 1",
        "MACHINE A1 3 3", "MACHINE B1 6 3", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_rest_of_a_rerouted_route_and_the_whole_route_as_created():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A2,B1
        REROUTE at=1 name=aaa route=B2,A1
        CANCEL at=2 name=aaa
    """
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "1 REROUTE aaa", "1 QUEUE aaa B", "1 START aaa B1",
            "2 CANCELLED aaa", "2 REPLACE aaa aaar"]
    features = {"reroute": {"mode": "NOW"}, "cancel": {"mode": "NOW"}}
    # aaa leaves A1 at 1 with the new route B2,A1 and is cancelled on B1 at 2. The rest of its route, as REROUTE left
    # it, is B2,A1; its whole route is the one it was created with, A2,B1.
    rest = run(spec_of(stations=(1, 1), features={**features, "replace": replace("REST")}), workload)
    assert rest == head + [
        "2 QUEUE aaar B", "2 START aaar B1", "4 FINISH aaar B1", "4 QUEUE aaar A", "4 START aaar A1",
        "5 FINISH aaar A1", "5 DONE aaar",
        "END 5", "JOB aaa CANCELLED 2 2 0", "JOB aaar DONE 5 3 0", "MACHINE A1 2 2", "MACHINE B1 3 2",
    ]
    whole = run(spec_of(stations=(1, 1), features={**features, "replace": replace("WHOLE")}), workload)
    assert whole == head + [
        "2 QUEUE aaar A", "2 START aaar A1", "4 FINISH aaar A1", "4 QUEUE aaar B", "4 START aaar B1",
        "5 FINISH aaar B1", "5 DONE aaar",
        "END 5", "JOB aaa CANCELLED 2 2 0", "JOB aaar DONE 5 3 0", "MACHINE A1 3 2", "MACHINE B1 2 2",
    ]


def test_replace_needs_a_feature_that_scraps_or_cancels():
    d = BY_NAME["replace"]
    base = spec_of()
    assert not d.available(base)
    assert d.available(spec_of(features={"cancel": {"mode": "NOW"}}))
    assert d.available(spec_of(features={"inspection": INSPECTION}))
    assert d.available(spec_of(features={"qtime": {"limit": 6, "mode": "SCRAP"}}))
    assert not d.available(spec_of(features={"qtime": {"limit": 6, "mode": "EXPEDITE"}}))


def replace_witnesses(n_specs: int, seed: int = 0):
    """As witnessed_changes, on specs that have one of the features that scrap or cancel."""
    rnd = random.Random(seed)
    found = {}
    for k in range(n_specs):
        others = (["cancel"], ["inspection"], ["cancel", "inspection"])[k % 3]
        spec = with_features(sample_initial_spec(rnd), others, rnd)
        step = add_feature_step(spec, "replace", rnd)
        after = apply_all(spec, [step])
        if telling_workload(after, spec, step.focus, rnd) is not None:
            found["add"] = found.get("add", 0) + 1
        for s in param_steps(after, rnd):
            if "replace" in s.entities and telling_workload(s.patch(after), after, s.focus, rnd) is not None:
                key = s.summary.split(" now ")[1].split()[0]  # "gets" (the route) or "enters" (the queue)
                found[key] = found.get(key, 0) + 1
    return found


def test_replace_smoke_and_witnesses():
    smoke(["replace", "inspection", "cancel", "qtime", "reroute", "fixtures", "setups"], n_specs=20, n_workloads=15)
    found = replace_witnesses(n_specs=9)
    assert found.get("add", 0) >= 7, found
    # Where a replacement enters its first queue only shows when the queue order matters: under FIFO, or among jobs
    # that the rule ranks equal with ties by queue order.
    assert found.get("gets", 0) >= 6 and found.get("enters", 0) >= 2, found
