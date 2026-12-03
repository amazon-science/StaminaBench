"""Maximum flow time: the expiry of queued, busy and waiting jobs in creation order, before or right after the
completion step, a job on a machine cancelled at once or when it leaves the machine, and the meeting with a pending
cancel, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

FOUR = """
    RELEASE at=0 name=aaa prio=5 route=A25,B1
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=B1,W30,B1
    RELEASE at=1 name=ddd prio=5 route=A1
"""
FOUR_START = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
    "0 START aaa A1", "0 START ccc B1",
    "1 FINISH ccc B1", "1 WAIT ccc CURE", "1 RELEASE ddd", "1 QUEUE ddd A",
]


def maxflow(mode, point):
    return spec_of(stations=(1, 1), features={"maxflow": {"limit": 25, "mode": mode, "point": point}})


def test_expiry_at_the_start_of_the_tick_cancels_at_once():
    # aaa (A25) has no ticks left at the start of 25, but it expires before the completion step and leaves A1
    # without FINISH. bbb (queued) and ccc (curing) expire after it, in creation order. ddd, created at 1, starts on
    # the idle A1 at 25 and expires on it at 26, also with no ticks left.
    assert run(maxflow("NOW", "START"), FOUR) == FOUR_START + [
        "25 EXPIRED aaa", "25 CANCELLED aaa", "25 EXPIRED bbb", "25 CANCELLED bbb", "25 EXPIRED ccc",
        "25 CANCELLED ccc", "25 START ddd A1",
        "26 EXPIRED ddd", "26 CANCELLED ddd",
        "END 26", "JOB aaa CANCELLED 25 25 0", "JOB bbb CANCELLED 25 0 25", "JOB ccc CANCELLED 25 1 0",
        "JOB ddd CANCELLED 26 1 24", "MACHINE A1 26 2", "MACHINE B1 1 1",
    ]


def test_expiry_at_the_start_of_the_tick_waits_for_the_job_to_leave_its_machine():
    # aaa expires on A1 and is cancelled right after its FINISH in the completion step of 25, instead of moving to
    # B. ddd expires on A1 at 26 and is cancelled right after FINISH instead of finishing its route.
    assert run(maxflow("AFTER", "START"), FOUR) == FOUR_START + [
        "25 EXPIRED aaa", "25 EXPIRED bbb", "25 CANCELLED bbb", "25 EXPIRED ccc", "25 CANCELLED ccc",
        "25 FINISH aaa A1", "25 CANCELLED aaa", "25 START ddd A1",
        "26 EXPIRED ddd", "26 FINISH ddd A1", "26 CANCELLED ddd",
        "END 26", "JOB aaa CANCELLED 25 25 0", "JOB bbb CANCELLED 25 0 25", "JOB ccc CANCELLED 25 1 0",
        "JOB ddd CANCELLED 26 1 24", "MACHINE A1 26 2", "MACHINE B1 1 1",
    ]


def test_expiry_after_the_completion_step():
    # aaa ends A25 first and enters B, and then expires there with bbb and ccc. ddd finishes its route at 26 in the
    # completion step, before its expiry, which is then skipped.
    assert run(maxflow("AFTER", "COMPLETION"), FOUR) == FOUR_START + [
        "25 FINISH aaa A1", "25 QUEUE aaa B", "25 EXPIRED aaa", "25 CANCELLED aaa", "25 EXPIRED bbb",
        "25 CANCELLED bbb", "25 EXPIRED ccc", "25 CANCELLED ccc", "25 START ddd A1",
        "26 FINISH ddd A1", "26 DONE ddd",
        "END 26", "JOB aaa CANCELLED 25 25 0", "JOB bbb CANCELLED 25 0 25", "JOB ccc CANCELLED 25 1 0",
        "JOB ddd DONE 26 1 24", "MACHINE A1 26 2", "MACHINE B1 1 1",
    ]


def test_expiry_meets_a_pending_cancel_and_cancels_once():
    spec = spec_of(stations=(1,), features={"cancel": {"mode": "AFTER"},
                                            "maxflow": {"limit": 25, "mode": "NOW", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A40
        CANCEL at=3 name=aaa
    """)
    # aaa's cancel is pending from 3; it expires at 25 and is cancelled at once, with one CANCELLED.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "3 CANCEL_PENDING aaa",
        "25 EXPIRED aaa", "25 CANCELLED aaa",
        "END 25", "JOB aaa CANCELLED 25 25 0", "MACHINE A1 25 1",
    ]


def test_expired_job_on_a_machine_is_cancelled_once_after_its_preemption():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", features={
        "cancel": {"mode": "AFTER"}, "maxflow": {"limit": 25, "mode": "AFTER", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A40
        CANCEL at=5 name=aaa
        RELEASE at=26 name=bbb prio=9 route=A1
        CANCEL at=27 name=aaa
    """)
    # aaa's cancel is pending from 5 and it expires on A1 at 25. bbb (9) preempts it at 26: aaa is cancelled once,
    # right after PREEMPT, and bbb starts on A1. The CANCEL of the terminated aaa at 27 fails.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "5 CANCEL_PENDING aaa",
        "25 EXPIRED aaa",
        "26 RELEASE bbb", "26 QUEUE bbb A", "26 PREEMPT aaa A1", "26 CANCELLED aaa", "26 START bbb A1",
        "27 FINISH bbb A1", "27 DONE bbb", "27 CANCEL_FAILED aaa",
        "END 28", "JOB aaa CANCELLED 26 26 0", "JOB bbb DONE 27 1 0", "MACHINE A1 27 2",
    ]


def test_maxflow_smoke_and_witnesses():
    smoke(["maxflow", "cancel", "hold", "recall", "fixtures", "setups"], n_specs=12, n_workloads=12, seed=3)
    found = witnessed_changes("maxflow", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("An expired job on a machine is", 0) >= 7, found
    assert found.get("Jobs", 0) >= 7, found
    assert found.get("A job can", 0) >= 5, found
