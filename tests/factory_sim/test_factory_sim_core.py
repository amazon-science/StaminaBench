"""The core of the factory_sim simulator on hand-checked workloads, and the generation pipeline on a small dataset."""

import random
import subprocess
import sys

from factory_sim_helpers import run, smoke, spec_of

from staminabench.benchmarks.factory_sim.changes import sample_changes
from staminabench.benchmarks.factory_sim.describe import describe_spec
from staminabench.benchmarks.factory_sim.sampling import sample_initial_spec


def test_fifo_through_three_stations():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO")
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2,B1
        RELEASE at=0 name=bbb prio=5 route=A1,C2
    """)
    # aaa ends A2 at 2 and enters B at once (no transfer); bbb ends A1 at 3, and the completion step handles A1
    # before B1, so bbb's FINISH comes before aaa's.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "2 FINISH aaa A1", "2 QUEUE aaa B", "2 START bbb A1", "2 START aaa B1",
        "3 FINISH bbb A1", "3 QUEUE bbb C", "3 FINISH aaa B1", "3 DONE aaa", "3 START bbb C1",
        "5 FINISH bbb C1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 3 2", "MACHINE A1 3 2", "MACHINE B1 1 1", "MACHINE C1 2 1",
    ]


def test_priority_preemption_restart_head_and_transfer():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, urgent="LOW", preempted_to="HEAD", resume=False,
                   transfer=1)
    out = run(spec, """
        RELEASE at=0 name=low prio=7 route=A3,B1
        RELEASE at=1 name=top prio=2 route=A1,B1
    """)
    # top (2) is more urgent than low (7) and preempts it at 1; low loses its progress (3 ticks left again). Moves
    # to B take 1 tick each.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START top A1",
        "2 FINISH top A1", "2 WAIT top MOVE", "2 START low A1",
        "3 WAKE top", "3 QUEUE top B", "3 START top B1",
        "4 FINISH top B1", "4 DONE top",
        "5 FINISH low A1", "5 WAIT low MOVE",
        "6 WAKE low", "6 QUEUE low B", "6 START low B1",
        "7 FINISH low B1", "7 DONE low",
        "END 7", "JOB low DONE 7 5 1", "JOB top DONE 4 2 0", "MACHINE A1 5 3", "MACHINE B1 2 2",
    ]


def test_spt_ties_by_creation_and_idle_machine_pick():
    spec = spec_of(stations=(2,), rule="SPT", ties="CREATION", machine_pick="IDLE", wake_first=False)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=A1,W1,A2
        RELEASE at=0 name=bbb prio=1 route=A4
        RELEASE at=1 name=ccc prio=1 route=A2
        RELEASE at=1 name=ddd prio=1 route=A2
    """)
    # At 0 both machines are idle since 0: aaa takes A1, bbb A2. At 1 A1 is idle since 1 (aaa left it), ccc and ddd
    # tie on 2 ticks and go in creation order: ccc first, on A1. At 2 the commands step comes first, then aaa wakes
    # and enters A behind ddd; both have 2 ticks left, ddd was created later, so aaa (created first) starts first
    # once a machine is free: A1 at 3 (ccc ends), and ddd waits for A2 at 4.
    assert out[:16] == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A",
        "1 START ccc A1",
        "2 WAKE aaa", "2 QUEUE aaa A",
        "3 FINISH ccc A1",
    ]
    assert out[16:19] == ["3 DONE ccc", "3 START aaa A1", "4 FINISH bbb A2"]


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
    proc = subprocess.run([sys.executable, "-m", "staminabench.benchmarks.factory_sim.generate_dataset", "--output-dir",
                           str(tmp_path / "d"), "--n-scenarios", "2", "--n-turns", "3", "--num-changes-per-turn",
                           "10", "--jobs", "2"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-3000:]
    assert (tmp_path / "d" / "scenario_1" / "test_suites" / "turn_3" / "run_all_tests.py").exists()
