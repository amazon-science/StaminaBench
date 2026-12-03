"""Recall: RECALL of a busy machine, an idle one and one the factory does not have, two recalls in one tick, the place
in the queue, the progress, the rest of the machine, and the meetings with a pending cancel and a hold, on
hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=0 name=bbb prio=5 route=A2
    RELEASE at=0 name=ccc prio=5 route=A1
    RECALL at=1 machine=A1
    RECALL at=1 machine=A1
    RECALL at=1 machine=A3
"""
THREE_START = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
               "0 START aaa A1", "0 START bbb A2", "1 RECALLED aaa A1", "1 QUEUE aaa A", "1 RECALL_FAILED A1",
               "1 RECALL_FAILED A3"]


def test_recall_to_the_head_and_the_machine_rests():
    spec = spec_of(stations=(2,), resume=True, features={"recall": {"to": "HEAD", "rest": True}})
    # aaa leaves A1 at 1 with its 2 ticks left and enters A at its head, before ccc. The second recall of A1 finds it
    # idle, and the factory has no A3. A1 takes no job at 1, so aaa starts again at 2, on A1, with its 2 ticks.
    assert run(spec, THREE) == THREE_START + [
        "2 FINISH bbb A2", "2 DONE bbb", "2 START aaa A1", "2 START ccc A2",
        "3 FINISH ccc A2", "3 DONE ccc",
        "4 FINISH aaa A1", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 3 1", "JOB bbb DONE 2 2 0", "JOB ccc DONE 3 1 2", "MACHINE A1 3 2",
        "MACHINE A2 3 2",
    ]


def test_recall_to_the_tail_loses_progress_and_the_machine_takes_a_job_at_once():
    spec = spec_of(stations=(2,), resume=False, features={"recall": {"to": "TAIL", "rest": False}})
    # aaa loses its progress (3 ticks left again) and enters A at its tail, after ccc; A1 takes ccc in the dispatch
    # step of the same tick.
    assert run(spec, THREE) == THREE_START + [
        "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 FINISH bbb A2", "2 DONE bbb", "2 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 4 1", "JOB bbb DONE 2 2 0", "JOB ccc DONE 2 1 1", "MACHINE A1 5 3",
        "MACHINE A2 2 1",
    ]


def test_recall_meets_a_pending_cancel_and_a_hold():
    spec = spec_of(stations=(1,), features={
        "cancel": {"mode": "AFTER"}, "hold": {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"},
        "recall": {"to": "HEAD", "rest": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A2
        CANCEL at=1 name=aaa
        RECALL at=1 machine=A1
        HOLD at=2 name=bbb
        RECALL at=2 machine=A1
        FREE at=4 name=bbb
    """)
    # aaa's cancel is pending, so it is cancelled right after its RECALLED event. bbb, held on A1, is recalled at 2:
    # it enters HELD instead of the queue, keeps its last tick left, and enters the queue when it is freed at 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 CANCEL_PENDING aaa", "1 RECALLED aaa A1", "1 CANCELLED aaa", "1 START bbb A1",
        "2 HELD bbb", "2 RECALLED bbb A1",
        "4 FREED bbb", "4 QUEUE bbb A", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa CANCELLED 1 1 0", "JOB bbb DONE 5 2 1", "MACHINE A1 3 3",
    ]


def test_recall_smoke_and_witnesses():
    smoke(["recall", "hold", "cancel", "maxflow", "promote", "setups"], n_specs=12, n_workloads=12, seed=5)
    found = witnessed_changes("recall", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("A recalled job", 0) >= 3, found
    rest = found.get("A machine whose job was recalled", 0) + found.get("A machine whose job was recalled can", 0)
    assert rest >= 7, found
