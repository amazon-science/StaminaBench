"""The queue histogram on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_queue_lengths_full_form():
    spec = spec_of(stations=(1, 1), features={"histogram": {"count": "QUEUE", "form": "FULL"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2,B1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=5 route=A1
    """)
    # The queue of A holds bbb in run step 0, bbb and ccc in 1, ccc in 2 and none in 3: lengths 1, 2, 1, 0, so the
    # counts of 0, 1 and 2 are 1, 2 and 1. B's queue is empty in every run step: aaa enters it at 2 and starts at once.
    # The run has the ticks 0 to 3 (END 4).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A",
        "2 FINISH aaa A1", "2 QUEUE aaa B", "2 START bbb A1", "2 START aaa B1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 FINISH aaa B1", "3 DONE aaa", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 3 1 2", "JOB ccc DONE 4 1 2", "MACHINE A1 4 3",
        "MACHINE B1 1 1", "HISTOGRAM A 1 2 1", "HISTOGRAM B 4",
    ]


def test_load_counts_jobs_in_a_setup_sparse_form():
    spec = spec_of(stations=(2,), features={"setups": {"ticks": 1, "first": False},
                                            "histogram": {"count": "LOAD", "form": "SPARSE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2 fam=2
        RELEASE at=0 name=bbb prio=5 route=A1 fam=2
        RELEASE at=0 name=ccc prio=5 route=A1
    """)
    # Run step 0: ccc queued, aaa and bbb on A1 and A2: load 3. At 1 bbb is done and ccc starts on A2 with a setup
    # (family 2 to 1); in run step 1 the machine is set up, but ccc is on it and counts: load 2. Run step 2: only ccc.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1", "0 START bbb A2",
        "1 FINISH bbb A2", "1 DONE bbb", "1 START ccc A2", "1 SETUP A2 1",
        "2 FINISH aaa A1", "2 DONE aaa",
        "3 FINISH ccc A2", "3 DONE ccc",
        "END 3", "JOB aaa DONE 2 2 0", "JOB bbb DONE 1 1 0", "JOB ccc DONE 3 1 1", "MACHINE A1 2 1",
        "MACHINE A2 2 2", "SETUPS A1 2 0", "SETUPS A2 1 1", "HISTOGRAM A 1:1 2:1 3:1",
    ]


def test_held_job_in_its_queue_counts():
    spec = spec_of(stations=(1,), features={"hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"},
                                            "histogram": {"count": "QUEUE", "form": "FULL"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        HOLD at=0 name=bbb
        FREE at=3 name=bbb
    """)
    # bbb stays in the queue while it is held (queued STAY) and counts in run steps 0 to 2; it starts at 3, so the
    # queue is empty in run step 3: lengths 1, 1, 1, 0.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 HELD bbb", "0 START aaa A1",
        "2 FINISH aaa A1", "2 DONE aaa",
        "3 FREED bbb", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 4 1 3", "MACHINE A1 3 2", "HISTOGRAM A 1 3",
    ]


def test_blocked_jobs_do_not_count_in_the_load():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [1, 1], "order": "FIFO"},
                                              "histogram": {"count": "LOAD", "form": "SPARSE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B3
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=0 name=ccc prio=5 route=B2
    """)
    # bbb is blocked for A at 0 (aaa fills A) and for B at 2, when it holds A1: a blocked job is in no queue and on
    # no machine, so A's load is 1 in run steps 0 and 1 (a job on A1) and 0 from 2 on, also while bbb holds A1.
    # B's loads: 1 (ccc), 2 (aaa queued, ccc), 1 (aaa), 2, 2 (aaa on B1, bbb queued from 3), 1 (bbb).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 BLOCKED bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 UNBLOCKED bbb", "1 QUEUE bbb A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 BLOCKED bbb B", "2 FINISH ccc B1", "2 DONE ccc", "2 START aaa B1",
        "3 UNBLOCKED bbb", "3 QUEUE bbb B",
        "5 FINISH aaa B1", "5 DONE aaa", "5 START bbb B1",
        "6 FINISH bbb B1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 5 4 1 0", "JOB bbb DONE 6 2 2 2", "JOB ccc DONE 2 2 0 0", "MACHINE A1 2 2",
        "MACHINE B1 6 3", "BUFFER A 1 0", "BUFFER B 1 0", "HISTOGRAM A 0:4 1:2", "HISTOGRAM B 1:3 2:3",
    ]


def test_histogram_smoke_and_witnesses():
    smoke(["histogram", "hold", "buffers", "setups"], n_specs=8, n_workloads=10)
    found = witnessed_changes("histogram", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The queue histogram", "The queue histogram of a station"):
        assert found.get(key, 0) >= 4, found
