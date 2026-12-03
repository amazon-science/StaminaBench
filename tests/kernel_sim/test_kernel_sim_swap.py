"""Swapping on hand-checked workloads: the order of the swap-outs, swap-ins at once and from the memory queue, the
process limit, stopped and pending-kill processes, and swapping before compaction."""

import random

import pytest

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def memory(size=12, order="STRICT"):
    return {"size": size, "fit": "FIRST", "order": order}


@pytest.mark.parametrize("pick,outs", [
    ("LARGEST", ["3 SWAP_OUT aaa", "3 SWAP_OUT bbb"]),
    ("SMALLEST", ["3 SWAP_OUT bbb", "3 SWAP_OUT aaa"]),
])
def test_swap_out_and_in(pick, outs):
    spec = spec_of(cpus=1, policy="FCFS", features={"memory": memory(), "swap": {"pick": pick}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I6,C1 mem=5
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1 mem=4
        SPAWN at=0 name=ccc prio=5 prog=C3 mem=3
        SPAWN at=3 name=ddd prio=5 prog=C1 mem=6
    """)
    # The memory is full (aaa 0-4, bbb 5-8, ccc 9-11) when ddd arrives at 3, and aaa and bbb are BLOCKED. LARGEST
    # swaps out aaa (5 units) first: the hole 0-4 is too small, so bbb goes too; SMALLEST takes bbb (4) first, and the
    # hole 5-8 is too small too. Either way ddd gets 0. At 4 bbb wakes: the hole 6-8 is too small and no candidate is
    # left, so it waits for memory. At 5 ccc exits and bbb gets 6, then SWAP_IN, then the ready queue's tail. At 7 aaa
    # wakes after bbb exited, gets 0 at once and enters the ready queue.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 5", "0 ARRIVE ccc", "0 ALLOC ccc 9",
        "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 ARRIVE ddd", *outs, "3 ALLOC ddd 0",
        "4 WAKE bbb", "4 MEM_WAIT bbb",
        "5 EXIT ccc", "5 ALLOC bbb 6", "5 SWAP_IN bbb", "5 DISPATCH ddd 0",
        "6 EXIT ddd", "6 DISPATCH bbb 0",
        "7 EXIT bbb", "7 WAKE aaa", "7 ALLOC aaa 0", "7 SWAP_IN aaa", "7 DISPATCH aaa 0",
        "8 EXIT aaa",
        "END 8", "PROC aaa EXITED 8 2 0 0 1", "PROC bbb EXITED 7 2 2 6 1", "PROC ccc EXITED 5 3 2 9 0",
        "PROC ddd EXITED 6 1 2 0 0", "CPU 0 8 6",
    ]


def test_the_process_limit_never_holds_a_swapped_in_process():
    spec = spec_of(cpus=1, policy="FCFS", features={
        "memory": memory(size=8), "swap": {"pick": "LARGEST"}, "maxprocs": {"limit": 2, "pick": "FIFO"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1 mem=4
        SPAWN at=0 name=bbb prio=5 prog=C5 mem=4
        SPAWN at=2 name=ccc prio=5 prog=C1 mem=4
    """)
    # ccc swaps out aaa and gets 0, then the limit holds it (aaa and bbb are admitted). aaa wakes at 4 into a full
    # memory and waits. At 6 bbb exits: in the clean-up, memory comes before the process limit, so aaa gets 4 and
    # enters the ready queue first; the limit does not hold it although ccc is HELD. Then ccc is admitted.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 4", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 ARRIVE ccc", "2 SWAP_OUT aaa", "2 ALLOC ccc 0", "2 HOLD ccc",
        "4 WAKE aaa", "4 MEM_WAIT aaa",
        "6 EXIT bbb", "6 ALLOC aaa 4", "6 SWAP_IN aaa", "6 ADMIT ccc", "6 DISPATCH aaa 0",
        "7 EXIT aaa", "7 DISPATCH ccc 0",
        "8 EXIT ccc",
        "END 8", "PROC aaa EXITED 7 2 0 4 1 0", "PROC bbb EXITED 6 5 1 4 0 0", "PROC ccc EXITED 8 1 1 0 0 4",
        "CPU 0 8 4",
    ]


def test_stopped_and_pending_kill_swapped_out_processes():
    spec = spec_of(cpus=1, policy="FCFS", features={
        "kill": {"blocked": "ON_WAKE"}, "stop": {"cont_queue": "HEAD", "slice": "NEW"},
        "memory": memory(size=8, order="FIT"), "swap": {"pick": "SMALLEST"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1 mem=3
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1 mem=2
        SPAWN at=0 name=ccc prio=5 prog=C6 mem=3
        STOP at=3 name=aaa
        KILL at=3 name=bbb
        SPAWN at=3 name=ddd prio=5 prog=C1 mem=4
        CONT at=8 name=aaa
    """)
    # ddd needs 4 of a full memory: SMALLEST swaps out bbb (hole 3-4, too small), then aaa (hole 0-4). Both waits end
    # at 4, aaa's first: aaa is stopped, so it enters STOPPED without a block; bbb's kill is pending, so it is killed
    # instead of waking. The CONT at 8, after ccc exited, finds the hole 4-7: aaa gets 4, then SWAP_IN, and enters
    # the ready queue at its head, before ddd.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 3", "0 ARRIVE ccc", "0 ALLOC ccc 5",
        "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 STOPPED aaa", "3 KILL_PENDING bbb", "3 ARRIVE ddd", "3 SWAP_OUT bbb", "3 SWAP_OUT aaa", "3 ALLOC ddd 0",
        "4 KILLED bbb",
        "8 EXIT ccc", "8 CONTINUED aaa", "8 ALLOC aaa 4", "8 SWAP_IN aaa", "8 DISPATCH aaa 0",
        "9 EXIT aaa", "9 DISPATCH ddd 0",
        "10 EXIT ddd",
        "END 10", "PROC aaa EXITED 9 2 0 4 1", "PROC bbb KILLED 4 1 1 3 1", "PROC ccc EXITED 8 6 2 5 0",
        "PROC ddd EXITED 10 1 6 0 0", "CPU 0 10 5",
    ]


@pytest.mark.parametrize("pick,lines,second", [
    ("LARGEST", ["3 SWAP_OUT ddd", "3 COMPACT eee", "3 MOVE ccc 2", "3 ALLOC eee 5"],
     ["10 WAKE aaa", "10 DISPATCH aaa 1",
      "11 EXIT aaa", "11 WAKE ddd", "11 ALLOC ddd 5", "11 SWAP_IN ddd", "11 DISPATCH ddd 1"]),
    ("SMALLEST", ["3 SWAP_OUT aaa", "3 SWAP_OUT ddd", "3 COMPACT eee", "3 MOVE ccc 0", "3 ALLOC eee 3"],
     ["10 WAKE aaa", "10 ALLOC aaa 3", "10 SWAP_IN aaa", "10 DISPATCH aaa 1",
      "11 EXIT aaa", "11 WAKE ddd", "11 ALLOC ddd 3", "11 SWAP_IN ddd", "11 DISPATCH ddd 1"]),
])
def test_swap_outs_until_compaction_can_help(pick, lines, second):
    spec = spec_of(cpus=2, policy="FCFS", features={
        "memory": memory(), "compaction": {"direction": "DOWN"}, "swap": {"pick": pick}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I9,C1 mem=2
        SPAWN at=0 name=bbb prio=5 prog=C1 mem=3
        SPAWN at=0 name=ccc prio=5 prog=C20 mem=3
        SPAWN at=0 name=ddd prio=5 prog=C1,I9,C1 mem=4
        SPAWN at=3 name=eee prio=5 prog=C1 mem=7
    """)
    # Blocks aaa 0-1, bbb 2-4, ccc 5-7, ddd 8-11. bbb exits at 1, aaa and ddd block. eee needs 7 with 3 free units:
    # compaction cannot help, so a candidate is swapped out. LARGEST: ddd (4) gives 7 free units in the holes 2-4
    # and 8-11, so now the memory is compacted (ccc to 2) and eee gets 5. SMALLEST: aaa (2) gives only 5 free units,
    # so ddd goes too; then ccc moves to 0 and eee gets 3. A swapped-out process gets its block when it wakes. The
    # block field shows the latest ALLOC: ddd 5 or 3, and ccc keeps 5 after its move.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 2", "0 ARRIVE ccc", "0 ALLOC ccc 5",
        "0 ARRIVE ddd", "0 ALLOC ddd 8", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 BLOCK aaa IO", "1 EXIT bbb", "1 DISPATCH ccc 0", "1 DISPATCH ddd 1",
        "2 BLOCK ddd IO",
        "3 ARRIVE eee", *lines, "3 DISPATCH eee 1",
        "4 EXIT eee",
        *second,
        "12 EXIT ddd",
        "21 EXIT ccc",
        "END 21",
        f"PROC aaa EXITED 11 2 0 {0 if pick == 'LARGEST' else 3} {0 if pick == 'LARGEST' else 1}",
        "PROC bbb EXITED 1 1 0 2 0", "PROC ccc EXITED 21 20 1 5 0",
        f"PROC ddd EXITED 12 2 1 {5 if pick == 'LARGEST' else 3} 1", f"PROC eee EXITED 4 1 0 {lines[-1][-1]} 0",
        "CPU 0 21 2", "CPU 1 5 5",
    ]


def test_swap_smoke():
    smoke(["swap"], n_specs=8, n_workloads=10)
    smoke(["swap", "compaction", "oom", "kill", "stop", "maxprocs", "fork", "wait", "mutex"], n_specs=8,
          n_workloads=10, seed=5)


def test_swap_changes_have_witnesses():
    found = witnessed_changes("swap", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("Swapping", 0) >= 5, found


def test_swap_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["swap"] + rnd.sample(["fork", "kill", "maxprocs", "stop", "compaction"], rnd.randint(0, 5))
        text = describe_spec(with_features(sample_initial_spec(rnd), names, rnd))
        assert "{" not in text and "}" not in text and "SWAP_IN" in text
