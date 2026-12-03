"""Orphans: the children of a terminated job are cancelled depth first, adopted by its parent, or left without a
parent; the parent field; and the order with the clean-up of joining, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

SPLIT_CHILDREN = {"queue": "TAIL", "prio": "SAME", "first": "CHILDREN"}
SPLIT_JOB = {"queue": "TAIL", "prio": "SAME", "first": "JOB"}
NESTED = """
    RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,S2,C1
    CANCEL at=2 name=aaa.1
    CANCEL at=3 name=aaa
"""
NESTED_START = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
    "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 QUEUE aaa B", "1 START aaa.1 B1",
    "2 FINISH aaa.1 B1", "2 SPLIT aaa.1 aaa.1.1", "2 QUEUE aaa.1.1 C", "2 QUEUE aaa.1 C", "2 CANCELLED aaa.1",
]


def nested_spec(mode):
    return spec_of(stations=(1, 1, 1), features={"cancel": {"mode": "NOW"}, "split": SPLIT_CHILDREN,
                                                 "orphans": {"mode": mode}})


def test_done_job_cancels_its_children_depth_first():
    spec = spec_of(stations=(1, 1, 1), features={"split": SPLIT_JOB, "orphans": {"mode": "CANCEL"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,S2,C1
    """)
    # aaa goes on before its children and finishes its route at 3, while aaa.1, its child aaa.1.1 and aaa.2 are
    # queued at C. Its children are cancelled in creation order, and aaa.1's own child in aaa.1's clean-up, before
    # aaa.2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa B", "1 QUEUE aaa.1 B", "1 START aaa B1",
        "2 FINISH aaa B1", "2 SPLIT aaa aaa.2", "2 QUEUE aaa C", "2 QUEUE aaa.2 C", "2 START aaa.1 B1",
        "2 START aaa C1",
        "3 FINISH aaa.1 B1", "3 SPLIT aaa.1 aaa.1.1", "3 QUEUE aaa.1 C", "3 QUEUE aaa.1.1 C", "3 FINISH aaa C1",
        "3 DONE aaa", "3 CANCELLED aaa.1", "3 CANCELLED aaa.1.1", "3 CANCELLED aaa.2",
        "END 3", "JOB aaa DONE 3 3 0 -", "JOB aaa.1 CANCELLED 3 1 1 aaa", "JOB aaa.2 CANCELLED 3 0 1 aaa",
        "JOB aaa.1.1 CANCELLED 3 0 0 aaa.1", "MACHINE A1 1 1", "MACHINE B1 2 2", "MACHINE C1 1 1",
    ]


def test_cancelled_lots_cancel_their_children():
    out = run(nested_spec("CANCEL"), NESTED)
    # The cancel of aaa.1 cancels the queued aaa.1.1; the cancel of aaa at 3 cancels aaa.2. Every job has terminated
    # at the end check of 4.
    assert out == NESTED_START + [
        "2 CANCELLED aaa.1.1", "2 START aaa B1",
        "3 FINISH aaa B1", "3 SPLIT aaa aaa.2", "3 QUEUE aaa.2 C", "3 QUEUE aaa C", "3 CANCELLED aaa",
        "3 CANCELLED aaa.2",
        "END 4", "JOB aaa CANCELLED 3 2 1 -", "JOB aaa.1 CANCELLED 2 1 0 aaa", "JOB aaa.1.1 CANCELLED 2 0 0 aaa.1",
        "JOB aaa.2 CANCELLED 3 0 0 aaa", "MACHINE A1 1 1", "MACHINE B1 2 2", "MACHINE C1 0 0",
    ]


def test_children_adopted_by_the_parent_of_their_parent():
    out = run(nested_spec("ADOPT"), NESTED)
    # aaa.1.1 gets aaa, the parent of aaa.1, as its parent. aaa has no parent, so when it is cancelled at 3, its
    # child aaa.2 is adopted by none; aaa.1.1, now its child too, has terminated just before.
    assert out == NESTED_START + [
        "2 ADOPT aaa.1.1 aaa", "2 START aaa B1", "2 START aaa.1.1 C1",
        "3 FINISH aaa B1", "3 SPLIT aaa aaa.2", "3 QUEUE aaa.2 C", "3 QUEUE aaa C", "3 FINISH aaa.1.1 C1",
        "3 DONE aaa.1.1", "3 CANCELLED aaa", "3 ADOPT aaa.2 -", "3 START aaa.2 C1",
        "4 FINISH aaa.2 C1", "4 DONE aaa.2",
        "END 4", "JOB aaa CANCELLED 3 2 1 -", "JOB aaa.1 CANCELLED 2 1 0 aaa", "JOB aaa.1.1 DONE 3 1 0 aaa",
        "JOB aaa.2 DONE 4 1 0 -", "MACHINE A1 1 1", "MACHINE B1 2 2", "MACHINE C1 2 2",
    ]


def test_children_left_without_a_parent():
    out = run(nested_spec("ALONE"), NESTED)
    # aaa.1.1 loses its parent at 2 and is no child of aaa, so the cancel of aaa at 3 only touches aaa.2.
    assert out == NESTED_START + [
        "2 ORPHAN aaa.1.1", "2 START aaa B1", "2 START aaa.1.1 C1",
        "3 FINISH aaa B1", "3 SPLIT aaa aaa.2", "3 QUEUE aaa.2 C", "3 QUEUE aaa C", "3 FINISH aaa.1.1 C1",
        "3 DONE aaa.1.1", "3 CANCELLED aaa", "3 ORPHAN aaa.2", "3 START aaa.2 C1",
        "4 FINISH aaa.2 C1", "4 DONE aaa.2",
        "END 4", "JOB aaa CANCELLED 3 2 1 -", "JOB aaa.1 CANCELLED 2 1 0 aaa", "JOB aaa.1.1 DONE 3 1 0 -",
        "JOB aaa.2 DONE 4 1 0 -", "MACHINE A1 1 1", "MACHINE B1 2 2", "MACHINE C1 2 2",
    ]


JOINED = """
    RELEASE at=0 name=aaa prio=5 route=A1,S3,B1,J,A1
    CANCEL at=3 name=aaa
"""
JOINED_START = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
    "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 SPLIT aaa aaa.2", "1 QUEUE aaa.1 B", "1 QUEUE aaa.2 B",
    "1 QUEUE aaa B", "1 START aaa.1 B1",
    "2 FINISH aaa.1 B1", "2 WAIT aaa.1 JOIN", "2 START aaa.2 B1",
    "3 FINISH aaa.2 B1", "3 WAIT aaa.2 JOIN", "3 CANCELLED aaa", "3 MERGED aaa.2", "3 WAKE aaa.1", "3 QUEUE aaa.1 A",
]


def joined_spec(mode):
    return spec_of(stations=(1, 1), features={"split": SPLIT_CHILDREN, "join": {"late": "NONE"},
                                              "cancel": {"mode": "NOW"}, "orphans": {"mode": mode}})


def test_join_in_the_clean_up_comes_before_the_cancel_of_the_children():
    out = run(joined_spec("CANCEL"), JOINED)
    # The cancel of the queued aaa at 3 leaves aaa.1 and aaa.2 waiting at J: the clean-up of Joining comes first, so
    # the split joins, aaa.2 merges into aaa.1, and aaa.1 wakes into the queue of A; then aaa.1, a child of aaa that
    # has not terminated, is cancelled.
    assert out == JOINED_START + [
        "3 CANCELLED aaa.1",
        "END 4", "JOB aaa CANCELLED 3 1 2 -", "JOB aaa.1 CANCELLED 3 1 0 aaa", "JOB aaa.2 MERGED 3 1 1 aaa",
        "MACHINE A1 1 1", "MACHINE B1 2 2",
    ]
    out = run(joined_spec("ADOPT"), JOINED)
    # With adoption, aaa.1 is adopted by none, as aaa has no parent, and goes on.
    assert out == JOINED_START + [
        "3 ADOPT aaa.1 -", "3 START aaa.1 A1",
        "4 FINISH aaa.1 A1", "4 DONE aaa.1",
        "END 4", "JOB aaa CANCELLED 3 1 2 -", "JOB aaa.1 DONE 4 2 0 -", "JOB aaa.2 MERGED 3 1 1 aaa",
        "MACHINE A1 2 2", "MACHINE B1 2 2",
    ]


def test_orphans_smoke_and_witnesses():
    smoke(["orphans", "join", "lotsize", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("orphans", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert sum(n for key, n in found.items() if key.startswith("When a job terminates")) >= 14, found
