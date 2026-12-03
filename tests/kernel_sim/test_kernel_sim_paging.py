"""Paging on hand-checked workloads: hits, faults, FIFO and LRU eviction, shared frames, devices and termination."""

import random

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec

ONE_PROCESS = "SPAWN at=0 name=aaa prio=5 prog=C1,T1,C1,T2,C1,T1,C1,T3,C1,T1,C1"


def test_fifo_eviction():
    spec = spec_of(cpus=1, policy="FCFS", features={"paging": {"frames": 2, "replace": "FIFO", "fault": 2}})
    out = run(spec, ONE_PROCESS)
    # T1 and T2 fault into the two free frames (waits end at 1 + 2 and 4 + 2). The second T1 is a hit. T3 faults and
    # evicts page 1, which went into its frame first; so the last T1 faults again and evicts page 2.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "1 FAULT aaa 1", "1 BLOCK aaa PAGE",
        "3 WAKE aaa", "3 DISPATCH aaa 0",
        "4 FAULT aaa 2", "4 BLOCK aaa PAGE",
        "6 WAKE aaa", "6 DISPATCH aaa 0",
        "8 FAULT aaa 3", "8 EVICT aaa 1", "8 BLOCK aaa PAGE",
        "10 WAKE aaa", "10 DISPATCH aaa 0",
        "11 FAULT aaa 1", "11 EVICT aaa 2", "11 BLOCK aaa PAGE",
        "13 WAKE aaa", "13 DISPATCH aaa 0",
        "14 EXIT aaa",
        "END 14", "PROC aaa EXITED 14 6 0 4", "CPU 0 6 5",
    ]


def test_lru_eviction():
    spec = spec_of(cpus=1, policy="FCFS", features={"paging": {"frames": 2, "replace": "LRU", "fault": 2}})
    out = run(spec, ONE_PROCESS)
    # The hit on page 1 at 7 makes page 2 the least recently touched one, so T3 evicts page 2 and the last T1 hits.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "1 FAULT aaa 1", "1 BLOCK aaa PAGE",
        "3 WAKE aaa", "3 DISPATCH aaa 0",
        "4 FAULT aaa 2", "4 BLOCK aaa PAGE",
        "6 WAKE aaa", "6 DISPATCH aaa 0",
        "8 FAULT aaa 3", "8 EVICT aaa 2", "8 BLOCK aaa PAGE",
        "10 WAKE aaa", "10 DISPATCH aaa 0",
        "12 EXIT aaa",
        "END 12", "PROC aaa EXITED 12 6 0 3", "CPU 0 6 4",
    ]


def test_shared_frames_devices_and_termination():
    spec = spec_of(cpus=2, policy="FCFS", features={
        "devices": {"order": "FIFO", "factors": (1, 1)}, "paging": {"frames": 2, "replace": "FIFO", "fault": 3}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,T1,C1,T2,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C2,T1,C1,I1,C1 dev=1
        SPAWN at=8 name=ccc prio=5 prog=C1,T4,C1
    """)
    # Page 1 of aaa and page 1 of bbb are different pages, and they fill both frames. At 5 aaa's T2 evicts aaa's page
    # 1, the first one in. Faults are not device requests: no IO_START for them, though aaa has a device; bbb's I1 is
    # one. At 8 bbb exits and at 9 aaa exits (CPU 0 before CPU 1 in the completion step), freeing their frames
    # without EVICT, so ccc's fault at 9 finds a free frame.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 FAULT aaa 1", "1 BLOCK aaa PAGE",
        "2 FAULT bbb 1", "2 BLOCK bbb PAGE",
        "4 WAKE aaa", "4 DISPATCH aaa 0",
        "5 FAULT aaa 2", "5 EVICT aaa 1", "5 BLOCK aaa PAGE", "5 WAKE bbb", "5 DISPATCH bbb 0",
        "6 BLOCK bbb IO", "6 IO_START bbb 1",
        "7 WAKE bbb", "7 DISPATCH bbb 0",
        "8 EXIT bbb", "8 WAKE aaa", "8 ARRIVE ccc", "8 DISPATCH aaa 0", "8 DISPATCH ccc 1",
        "9 EXIT aaa", "9 FAULT ccc 4", "9 BLOCK ccc PAGE",
        "12 WAKE ccc", "12 DISPATCH ccc 0",
        "13 EXIT ccc",
        "END 13", "PROC aaa EXITED 9 3 0 2", "PROC bbb EXITED 8 4 0 1", "PROC ccc EXITED 13 2 0 1",
        "CPU 0 6 6", "CPU 1 3 2", "DEVICE 1 1 1", "DEVICE 2 0 0",
    ]


def test_paging_smoke():
    smoke(["paging"], n_specs=10, n_workloads=10)
    smoke(["paging", "devices", "fork", "kill", "quota"], n_specs=10, n_workloads=10, seed=3)


def test_paging_changes_have_witnesses():
    found = witnessed_changes("paging", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A fault", 0) >= 10, found  # the replacement and the fault time, one each per spec
    assert found.get("The machine", 0) >= 5, found


def test_paging_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["paging"] + rnd.sample(['fork', 'devices'], rnd.randint(0, 2))
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        text = describe_spec(spec)
        assert "{" not in text and "}" not in text
