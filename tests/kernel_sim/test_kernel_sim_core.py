"""The core of the kernel_sim simulator on hand-checked workloads, and the generation pipeline on a small dataset."""

import random
import subprocess
import sys

from kernel_sim_helpers import run, smoke, spec_of

from staminabench.benchmarks.kernel_sim.changes import sample_changes
from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def test_round_robin_with_io():
    spec = spec_of(cpus=1, policy="RR", slice_=2)
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3,I2,C1
        SPAWN at=1 name=bbb prio=5 prog=C2
    """)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "1 ARRIVE bbb",
        "2 EXPIRE aaa", "2 DISPATCH bbb 0",
        "4 EXIT bbb", "4 DISPATCH aaa 0",
        "5 BLOCK aaa IO",
        "7 WAKE aaa", "7 DISPATCH aaa 0",
        "8 EXIT aaa",
        "END 8", "PROC aaa EXITED 8 4 2", "PROC bbb EXITED 4 2 1", "CPU 0 6 4",
    ]


def test_priority_preemption_head_and_kept_slice():
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=3, preempt=True, urgent="LOW", preempted_to="HEAD",
                   keep_slice=True)
    out = run(spec, """
        SPAWN at=0 name=low prio=7 prog=C5
        SPAWN at=1 name=mid prio=5 prog=C4
        SPAWN at=2 name=top prio=2 prog=C1
    """)
    # mid preempts low at 1; top preempts mid at 2; mid resumes with 1 tick of its slice used, expires at 4.
    assert out[:12] == [
        "0 ARRIVE low", "0 DISPATCH low 0",
        "1 ARRIVE mid", "1 PREEMPT low", "1 DISPATCH mid 0",
        "2 ARRIVE top", "2 PREEMPT mid", "2 DISPATCH top 0",
        "3 EXIT top", "3 DISPATCH mid 0",
        "5 EXPIRE mid", "5 DISPATCH mid 0",
    ]


def test_commands_before_wakeups_and_last_cpu():
    spec = spec_of(cpus=2, policy="FCFS", wake_first=False, cpu_pick="LAST")
    out = run(spec, """
        SPAWN at=0 name=aaa prio=1 prog=C1,I1,C1
        SPAWN at=0 name=bbb prio=1 prog=C3
        SPAWN at=2 name=ccc prio=1 prog=C1
    """)
    assert out[:8] == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 BLOCK aaa IO",
        "2 ARRIVE ccc", "2 WAKE aaa", "2 DISPATCH ccc 0",
    ]


def test_texts_render_and_turns_sample():
    rnd = random.Random(5)
    for _ in range(5):
        spec = sample_initial_spec(rnd)
        assert "## Ticks" in describe_spec(spec)
        turn = sample_changes(rnd, spec, 10)
        assert 1 <= len(turn.steps) <= 10
        assert len(turn.witnesses) == len(turn.steps)


def test_core_smoke():
    smoke([], n_specs=10, n_workloads=10)


def test_small_dataset_validates(tmp_path):
    proc = subprocess.run([sys.executable, "-m", "staminabench.benchmarks.kernel_sim.generate_dataset", "--output-dir",
                           str(tmp_path / "d"), "--n-scenarios", "2", "--n-turns", "3", "--num-changes-per-turn",
                           "10", "--jobs", "2"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-3000:]
    assert (tmp_path / "d" / "scenario_1" / "test_suites" / "turn_3" / "run_all_tests.py").exists()
