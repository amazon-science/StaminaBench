"""Signals (the command SIGNAL gives a process a handler that it runs on its CPU before its program, and can end an I/O
wait or a sleep) on hand-checked workloads. Every expected output was derived from the texts of the specification,
tick by tick, as written in the comments."""

import pytest

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def signals_spec(blocked="WAIT", order="FIFO", policy="FCFS", cpus=1, **features):
    return spec_of(cpus=cpus, policy=policy, slice_=3,
                   features={"signals": {"blocked": blocked, "order": order}, **features})


def test_a_handler_runs_in_the_time_slice_and_ends_in_the_completion_step():
    # RR with slices of 3. aaa runs C4 at 0 (3 left). The handler of 2 ticks runs at 1 and 2 (slice ticks 2 and 3),
    # and the C4 still has 3 ticks left. At 3: HANDLED, then the expiry check finds a whole slice: EXPIRE, and aaa is
    # dispatched again. It runs its 3 ticks at 3, 4 and 5 and exits at 6.
    out = run(signals_spec(policy="RR"), """
        SPAWN at=0 name=aaa prio=5 prog=C4
        SIGNAL at=1 name=aaa ticks=2
    """)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "1 SIGNALED aaa 2",
        "3 HANDLED aaa", "3 EXPIRE aaa", "3 DISPATCH aaa 0",
        "6 EXIT aaa",
        "END 6", "PROC aaa EXITED 6 6 0 1", "CPU 0 6 2",
    ]


@pytest.mark.parametrize("order,ends", [("FIFO", ["4 HANDLED aaa", "5 HANDLED aaa"]),
                                        ("LIFO", ["3 HANDLED aaa", "5 HANDLED aaa"])])
def test_the_order_of_several_handlers(order, ends):
    # aaa runs C2 at 0 (1 left). Handler h1 of 3 ticks from 1, handler h2 of 1 tick from 2. FIFO: h1 runs at 1, 2 and
    # 3 and ends at 4, then h2 runs at 4 and ends at 5. LIFO: h2 interrupts h1 (1 tick run, 2 left) at 2 and ends at
    # 3, then h1 runs at 3 and 4 and ends at 5. Either way the C2 runs its last tick at 5, and aaa exits at 6.
    out = run(signals_spec(order=order), """
        SPAWN at=0 name=aaa prio=5 prog=C2
        SIGNAL at=1 name=aaa ticks=3
        SIGNAL at=2 name=aaa ticks=1
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 SIGNALED aaa 3", "2 SIGNALED aaa 1"] + ends + [
        "6 EXIT aaa", "END 6", "PROC aaa EXITED 6 6 0 2", "CPU 0 6 1"]


WAITING = """
    SPAWN at=0 name=aaa prio=5 prog=C1,I6,C1
    SIGNAL at=3 name=aaa ticks=1
    SIGNAL at=3 name=zzz ticks=2
    SIGNAL at=9 name=aaa ticks=1
"""


def test_a_blocked_process_waits_on_or_is_interrupted():
    # aaa blocks on I6 at 1 (until 7). No process is named zzz. WAIT: the wait goes on; aaa wakes at 7, runs the
    # handler at 7, HANDLED at 8, runs C1 at 8 and exits at 9. The SIGNAL at 9 comes after the exit in that tick:
    # SIGNAL_FAILED, and the run ends at 10.
    assert run(signals_spec("WAIT"), WAITING) == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO",
        "3 SIGNALED aaa 1", "3 SIGNAL_FAILED zzz",
        "7 WAKE aaa", "7 DISPATCH aaa 0", "8 HANDLED aaa", "9 EXIT aaa", "9 SIGNAL_FAILED aaa",
        "END 10", "PROC aaa EXITED 9 3 0 1", "CPU 0 3 2",
    ]
    # INTERRUPT: the I/O wait ends at 3, right after SIGNALED: aaa wakes and is dispatched at 3, runs the handler at
    # 3, HANDLED at 4, runs C1 at 4 and exits at 5.
    assert run(signals_spec("INTERRUPT"), WAITING) == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO",
        "3 SIGNALED aaa 1", "3 INTERRUPTED aaa", "3 WAKE aaa", "3 SIGNAL_FAILED zzz", "3 DISPATCH aaa 0",
        "4 HANDLED aaa", "5 EXIT aaa", "9 SIGNAL_FAILED aaa",
        "END 10", "PROC aaa EXITED 5 3 0 1", "CPU 0 3 2",
    ]


def test_a_sleep_is_interrupted_and_a_mutex_wait_is_not():
    # t1: aaa takes mutex 1. t2: aaa sleeps on S6 (until 8), bbb is dispatched. t3: bbb blocks on L1. t4: bbb's
    # MUTEX wait goes on with its handler; aaa's sleep ends at once and aaa is dispatched, runs its handler at 4 and
    # 5, HANDLED at 6, runs C1 at 6. t7: U1 passes mutex 1 to bbb, which wakes; aaa runs C1 at 7 and exits at 8.
    # bbb is dispatched at 8 and runs its handler first, HANDLED at 9, C1 at 9, exits at 10 and releases mutex 1.
    spec = signals_spec("INTERRUPT", sleep={"mode": "FOR"}, mutex={"handoff": "FIFO"})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C1,S6,C1,U1,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,L1,C1
        SIGNAL at=4 name=bbb ticks=1
        SIGNAL at=4 name=aaa ticks=2
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "1 LOCK aaa 1",
        "2 BLOCK aaa SLEEP", "2 DISPATCH bbb 0",
        "3 BLOCK bbb MUTEX",
        "4 SIGNALED bbb 1", "4 SIGNALED aaa 2", "4 INTERRUPTED aaa", "4 WAKE aaa", "4 DISPATCH aaa 0",
        "6 HANDLED aaa",
        "7 UNLOCK aaa 1", "7 LOCK bbb 1", "7 WAKE bbb",
        "8 EXIT aaa", "8 DISPATCH bbb 0",
        "9 HANDLED bbb",
        "10 EXIT bbb", "10 UNLOCK bbb 1",
        "END 10", "PROC aaa EXITED 8 6 0 1", "PROC bbb EXITED 10 3 3 1", "CPU 0 9 4",
        "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ]


def test_a_spinner_runs_its_handler_only_once_it_took_the_spin_lock():
    # t1: aaa takes spin lock 1. t2: bbb reaches O1 and spins (at 2 and 3). Its handler of 1 tick from 3 waits while it
    # spins. t4: aaa releases the lock at Z1, then bbb, on CPU 1, takes it: it runs the handler at 4, HANDLED at 5,
    # runs C1 at 5 and exits at 6, releasing the lock.
    spec = signals_spec(cpus=2, spinlock={"spin": 5, "count": "ROW"})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,O1,C3,Z1,C1
        SPAWN at=0 name=bbb prio=5 prog=C2,O1,C1
        SIGNAL at=3 name=bbb ticks=1
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 SPIN_LOCK aaa 1",
        "2 SPIN bbb 1",
        "3 SIGNALED bbb 1",
        "4 SPIN_UNLOCK aaa 1", "4 SPIN_LOCK bbb 1",
        "5 EXIT aaa", "5 HANDLED bbb",
        "6 EXIT bbb", "6 SPIN_UNLOCK bbb 1",
        "END 6", "PROC aaa EXITED 5 5 0 0 0", "PROC bbb EXITED 6 6 0 2 1", "CPU 0 5 1", "CPU 1 6 1",
        "SPINLOCK 1 - 0 0", "SPINLOCK 2 - 0 0",
    ]


def test_signals_smoke():
    smoke(["signals"], n_specs=10, n_workloads=10)
    smoke(["signals", "spinlock", "stop", "kill", "sleep", "devices", "ioqueue", "swap", "memory", "maxprocs",
           "switchcost", "idle", "sjf", "hrrn", "vfork", "cpulimit", "quota", "mlfq", "exec", "respawn"],
          n_specs=10, n_workloads=10, seed=2)


def test_signals_changes_have_witnesses():
    found = witnessed_changes("signals")
    assert found.get("add", 0) >= 8, found
    assert found.get("A signal", 0) >= 7, found
    assert found.get("A process with several handlers", 0) >= 7, found
