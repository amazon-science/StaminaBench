"""Hold: HOLD and FREE in every state of a job, commands of one tick in file order, the order of the wakeups and
commands steps, a held job in its queue under PRIORITY with preemption, and a hold meeting a pending cancel, on
hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def hold_params(queued="LEAVE", busy="FINISH", free_to="HEAD"):
    return {"queued": queued, "busy": busy, "free_to": free_to}


def test_queued_and_busy_jobs_failures_and_free_to_the_head():
    spec = spec_of(stations=(1, 1), features={"hold": hold_params()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3,B1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=A2
        HOLD at=1 name=bbb
        HOLD at=1 name=aaa
        HOLD at=1 name=zzz
        HOLD at=1 name=bbb
        FREE at=2 name=ccc
        FREE at=4 name=bbb
        FREE at=5 name=aaa
    """)
    # At 1 the queued bbb leaves its queue (LEAVE); aaa, on A1, stays on it; zzz was never created and bbb is
    # already held, so both fail. ccc is not held at 2. aaa ends A3 at 3 and enters HELD instead of going on to B.
    # At 4 bbb, which left its queue, enters A at its head, before ddd, and starts at once. At 5 aaa, held after an
    # operation, goes on with its route: it moves to B.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 HELD bbb", "1 HELD aaa", "1 HOLD_FAILED zzz", "1 HOLD_FAILED bbb",
        "2 FREE_FAILED ccc",
        "3 FINISH aaa A1", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 FREED bbb", "4 QUEUE bbb A", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 FREED aaa", "5 QUEUE aaa B", "5 START ddd A1", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "7 FINISH ddd A1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 6 4 0", "JOB bbb DONE 5 1 1", "JOB ccc DONE 4 1 3", "JOB ddd DONE 7 2 5",
        "MACHINE A1 7 4", "MACHINE B1 1 1",
    ]


def test_held_job_stays_in_its_queue_and_a_preempted_held_job_is_held_instead_of_queued():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"hold": hold_params(queued="STAY", free_to="TAIL")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A4
        RELEASE at=0 name=bbb prio=9 route=A1
        HOLD at=0 name=bbb
        HOLD at=1 name=ccc
        RELEASE at=1 name=ccc prio=5 route=A1
        HOLD at=1 name=aaa
        FREE at=3 name=bbb
        FREE at=3 name=aaa
        HOLD at=3 name=ccc
        FREE at=3 name=ccc
    """)
    # bbb (9) is held in its queue at 0 and left out of the rule order, so aaa (3) starts; bbb neither starts nor
    # preempts while held. At 1 ccc (5) preempts the held aaa, which keeps its 3 ticks left and enters HELD instead of
    # the queue. Freed at 3, bbb is back in the rule order at its place, and aaa enters the queue at its tail; bbb is
    # the most urgent and starts. bbb's queue time grows while it is held in the queue. The first HOLD of ccc comes
    # one line before its RELEASE and fails; at 3 ccc has terminated, so its HOLD fails and it is not held for FREE.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 HELD bbb", "0 START aaa A1",
        "1 HOLD_FAILED ccc", "1 RELEASE ccc", "1 QUEUE ccc A", "1 HELD aaa", "1 PREEMPT aaa A1", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc",
        "3 FREED bbb", "3 FREED aaa", "3 QUEUE aaa A", "3 HOLD_FAILED ccc", "3 FREE_FAILED ccc", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START aaa A1",
        "7 FINISH aaa A1", "7 DONE aaa",
        "END 7", "JOB aaa DONE 7 4 1", "JOB bbb DONE 4 1 3", "JOB ccc DONE 2 1 0", "MACHINE A1 6 4",
    ]


WAITS = """
    RELEASE at=0 name=aaa prio=5 route=A1,B2
    RELEASE at=0 name=bbb prio=5 route=A1,W2,A3
    HOLD at=2 name=aaa
    HOLD at=4 name=bbb
    FREE at=5 name=bbb
    FREE at=5 name=aaa
"""
WAITS_TAIL = [
    "5 FREED bbb", "5 QUEUE bbb A", "5 FREED aaa", "5 QUEUE aaa B", "5 START bbb A1", "5 START aaa B1",
    "7 FINISH aaa B1", "7 DONE aaa",
    "8 FINISH bbb A1", "8 DONE bbb",
    "END 8", "JOB aaa DONE 7 3 0", "JOB bbb DONE 8 4 1", "MACHINE A1 5 3", "MACHINE B1 2 1",
]


def test_held_waiting_jobs_with_commands_before_wakeups():
    spec = spec_of(stations=(1, 1), transfer=1, wake_first=False, features={"hold": hold_params()})
    out = run(spec, WAITS)
    # The commands step comes first: aaa, in its move wait, is held at 2, and when its wait ends in the wakeups step
    # of 2 it writes no WAKE and enters HELD; the same for bbb's cure at 4. Freed at 5, bbb goes on with its route
    # (A3 is at the station of its last operation, so it enters A at once), and aaa, whose move ended while held,
    # enters the queue of B, the station it moved to.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa MOVE", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb CURE", "2 HELD aaa",
        "4 HELD bbb",
    ] + WAITS_TAIL


def test_held_waiting_jobs_with_wakeups_before_commands():
    spec = spec_of(stations=(1, 1), transfer=1, wake_first=True, features={"hold": hold_params()})
    out = run(spec, WAITS)
    # The wakeups step comes first: aaa wakes at 2 and enters B, then its HOLD makes it leave the queue; bbb wakes at
    # 4, enters A and leaves it when held. Freed at 5, both enter their queues again, at the head.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa MOVE", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb CURE", "2 WAKE aaa", "2 QUEUE aaa B", "2 HELD aaa",
        "4 WAKE bbb", "4 QUEUE bbb A", "4 HELD bbb",
    ] + WAITS_TAIL


def test_busy_job_leaves_its_machine_and_a_pending_cancel_ends_it():
    spec = spec_of(stations=(1,), resume=False, features={
        "cancel": {"mode": "AFTER"}, "hold": hold_params(queued="STAY", busy="LEAVE", free_to="TAIL")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=5 route=A2
        HOLD at=1 name=aaa
        CANCEL at=2 name=bbb
        HOLD at=2 name=bbb
        FREE at=2 name=aaa
    """)
    # At 1 aaa leaves A1 at once when held, without FINISH, and loses its progress (resume off): 3 ticks left again.
    # bbb starts on the idle A1. At 2 bbb's cancel is pending, so its HOLD makes it leave the machine and it is
    # cancelled right after HELD. aaa, which left its machine when held, enters the queue at its tail, after ccc.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 HELD aaa", "1 START bbb A1",
        "2 CANCEL_PENDING bbb", "2 HELD bbb", "2 CANCELLED bbb", "2 FREED aaa", "2 QUEUE aaa A", "2 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START aaa A1",
        "7 FINISH aaa A1", "7 DONE aaa",
        "END 7", "JOB aaa DONE 7 4 2", "JOB bbb CANCELLED 2 1 1", "JOB ccc DONE 4 2 2", "MACHINE A1 7 4",
    ]


def test_held_fixture_waiter_and_expiry_in_the_held_state():
    spec = spec_of(stations=(1, 1), features={
        "fixtures": {"counts": [1, 1], "handoff": "FIFO"}, "hold": hold_params(),
        "maxflow": {"limit": 25, "mode": "NOW", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,B3,R1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,F1,B1
        HOLD at=2 name=bbb
    """)
    # bbb waits for the fixture of type 1 from 2 and is held while it waits. aaa returns the fixture at 4: the held
    # bbb takes it, its wait ends while held, and it enters HELD without WAKE. It is never freed and expires in the
    # state HELD at 25; its clean-up returns the fixture.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH bbb A1", "2 WAIT bbb FIXTURE", "2 HELD bbb",
        "4 FINISH aaa B1", "4 RETURN aaa 1", "4 TAKE bbb 1", "4 QUEUE aaa A", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "25 EXPIRED bbb", "25 CANCELLED bbb", "25 RETURN bbb 1",
        "END 25", "JOB aaa DONE 5 5 0", "JOB bbb CANCELLED 25 1 1", "MACHINE A1 3 3", "MACHINE B1 3 1",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_hold_smoke_and_witnesses():
    smoke(["hold", "cancel", "maxflow", "recall", "expedite", "promote", "fixtures", "setups"], n_specs=12,
          n_workloads=12, seed=1)
    found = witnessed_changes("hold", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("A queued job that is held", 0) >= 7, found
    assert found.get("A job on a machine that is held", 0) >= 7, found
    assert found.get("A freed job that enters a queue", 0) >= 2, found
