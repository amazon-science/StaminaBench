"""The watchdog (a process BLOCKED for `limit` run steps, in a row or in all, is killed at the start of the next tick)
on hand-checked workloads. Every expected output was derived from the texts of the specification, tick by tick, as
written in the comments."""

import pytest

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def watchdog_spec(limit, count, cpus=1, **features):
    return spec_of(cpus=cpus, policy="FCFS", features={"watchdog": {"limit": limit, "count": count}, **features})


@pytest.mark.parametrize("count,bbb", [("ROW", "PROC bbb EXITED 5 2 1 0"), ("TOTAL", "PROC bbb EXITED 5 2 1 2")])
def test_a_long_wait_is_killed_before_its_wakeup(count, bbb):
    # t1: aaa blocks on I5 (its wait would end at 6), bbb runs. t2: bbb blocks on I2 (until 4). Run steps 1, 2 and 3
    # find aaa BLOCKED: count 3 at the start of t4, so the watchdog kills it before the wakeups step. bbb has the count
    # 2 then; it wakes at 4 and runs, which sets its count to 0 under ROW and keeps it at 2 under TOTAL.
    out = run(watchdog_spec(3, count), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I5,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO",
        "4 WATCHDOG aaa", "4 KILLED aaa", "4 WAKE bbb", "4 DISPATCH bbb 0",
        "5 EXIT bbb",
        "END 5", "PROC aaa KILLED 4 1 0 3", bbb, "CPU 0 3 3",
    ]


def test_total_counts_waits_that_are_not_in_a_row():
    workload = "SPAWN at=0 name=ccc prio=5 prog=C1,I2,C1,I2,C1"
    # ROW: the first wait (run steps 1 and 2) reaches 2, the run at 3 sets it to 0, the second wait (run steps 4 and
    # 5) reaches 2 again: never 3. ccc wakes at 6, runs at 6 and exits at 7.
    assert run(watchdog_spec(3, "ROW"), workload) == [
        "0 ARRIVE ccc", "0 DISPATCH ccc 0", "1 BLOCK ccc IO", "3 WAKE ccc", "3 DISPATCH ccc 0", "4 BLOCK ccc IO",
        "6 WAKE ccc", "6 DISPATCH ccc 0", "7 EXIT ccc",
        "END 7", "PROC ccc EXITED 7 3 0 0", "CPU 0 3 3",
    ]
    # TOTAL: 2 after the first wait, the run at 3 keeps it, 3 after the run step of 4: killed at the start of 5.
    assert run(watchdog_spec(3, "TOTAL"), workload) == [
        "0 ARRIVE ccc", "0 DISPATCH ccc 0", "1 BLOCK ccc IO", "3 WAKE ccc", "3 DISPATCH ccc 0", "4 BLOCK ccc IO",
        "5 WATCHDOG ccc", "5 KILLED ccc",
        "END 5", "PROC ccc KILLED 5 2 0 3", "CPU 0 2 2",
    ]


def test_kills_go_in_block_order_and_skip_a_process_that_a_clean_up_woke():
    # t1: aaa takes mutex 1. t2: on CPU 0 aaa blocks on I9, then on CPU 1 bbb blocks on L1: both have the count 3 at
    # the start of t5. aaa blocked first: WATCHDOG and KILLED; its clean-up releases mutex 1, which bbb takes, and bbb
    # wakes. bbb is then READY, so the watchdog skips it. bbb runs its C1 at 5 and exits at 6, releasing mutex 1.
    spec = watchdog_spec(3, "ROW", cpus=2, mutex={"handoff": "FIFO"})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C1,I9,C1
        SPAWN at=0 name=bbb prio=5 prog=C2,L1,C1
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 LOCK aaa 1",
        "2 BLOCK aaa IO", "2 BLOCK bbb MUTEX",
        "5 WATCHDOG aaa", "5 KILLED aaa", "5 UNLOCK aaa 1", "5 LOCK bbb 1", "5 WAKE bbb", "5 DISPATCH bbb 0",
        "6 EXIT bbb", "6 UNLOCK bbb 1",
        "END 6", "PROC aaa KILLED 5 2 0 3", "PROC bbb EXITED 6 3 0 0", "CPU 0 3 2", "CPU 1 2 1",
        "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ]


def test_pending_kills_and_stopped_processes():
    # A pending kill does not keep the watchdog away: aaa blocks at 1 (until 7), its kill is pending at 2, and the
    # count 3 at the start of 4 kills it with WATCHDOG.
    out = run(watchdog_spec(3, "ROW", kill={"blocked": "ON_WAKE"}), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I6,C1
        KILL at=2 name=aaa
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "2 KILL_PENDING aaa",
                   "4 WATCHDOG aaa", "4 KILLED aaa", "END 4", "PROC aaa KILLED 4 1 0 3", "CPU 0 1 1"]
    stop = {"stop": {"cont_queue": "TAIL", "slice": "NEW"}}
    # A stopped process that is BLOCKED counts: aaa blocks at 1 (until 6) and is stopped at 2; killed at the start of
    # 4. The CONT at 6 then finds no stopped process; the run ends at 7, once the CONT has taken effect.
    out = run(watchdog_spec(3, "ROW", **stop), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I5,C1
        STOP at=2 name=aaa
        CONT at=6 name=aaa
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "2 STOPPED aaa",
                   "4 WATCHDOG aaa", "4 KILLED aaa", "6 CONT_FAILED aaa", "END 7", "PROC aaa KILLED 4 1 0 3",
                   "CPU 0 1 1"]
    # A process in the state STOPPED is not BLOCKED: bbb's wait (run steps 1 and 2) ends at 3 while it is stopped, so
    # it enters STOPPED and its count goes back to 0 in the run step of 3. Continued at 7, it runs at 7, exits at 8.
    out = run(watchdog_spec(3, "ROW", **stop), """
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1
        STOP at=2 name=bbb
        CONT at=7 name=bbb
    """)
    assert out == ["0 ARRIVE bbb", "0 DISPATCH bbb 0", "1 BLOCK bbb IO", "2 STOPPED bbb", "7 CONTINUED bbb",
                   "7 DISPATCH bbb 0", "8 EXIT bbb", "END 8", "PROC bbb EXITED 8 2 0 0", "CPU 0 2 2"]


def test_watchdog_smoke():
    smoke(["watchdog"], n_specs=10, n_workloads=10)
    smoke(["watchdog", "kill", "stop", "mutex", "deadlock", "oom", "swap", "maxprocs", "vfork", "wait", "orphans",
           "quota", "credit", "cpulimit", "sleep", "devices", "ioqueue"], n_specs=10, n_workloads=10, seed=3)


def test_watchdog_changes_have_witnesses():
    found = witnessed_changes("watchdog")
    assert found.get("add", 0) >= 8, found
    assert found.get("The watchdog", 0) >= 7, found
    assert found.get("The watchdog count of a process", 0) >= 7, found
