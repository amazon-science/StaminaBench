"""Start quotas on hand-checked workloads: the windows and the QUOTA event, no preemption at a station that reached
its quota, the two modes with a restart after a preemption, and the place of QUOTA after a SETUP event."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def quota(q, w, mode="ALL"):
    return {"q": q, "w": w, "mode": mode}


def test_the_windows_and_the_quota_event():
    # q 2, w 6: station A starts at most 2 operations in ticks 0 to 5, 6 to 11, 12 to 17. aaa and bbb take A1 and A2
    # at 0; the START of bbb makes the count 2, so QUOTA A comes right after it and ccc, ddd and eee wait, although
    # both machines are idle from 1. At 6 the count is 0 again: ccc and ddd start, and eee waits until 12.
    spec = spec_of(stations=(2,), features={"quota": quota(2, 6)})
    names = ("aaa", "bbb", "ccc", "ddd", "eee")
    workload = "\n".join(f"RELEASE at=0 name={n} prio=5 route=A1" for n in names)
    assert run(spec, workload) == [e for n in names for e in (f"0 RELEASE {n}", f"0 QUEUE {n} A")] + [
        "0 START aaa A1", "0 START bbb A2", "0 QUOTA A",
        "1 FINISH aaa A1", "1 DONE aaa", "1 FINISH bbb A2", "1 DONE bbb",
        "6 START ccc A1", "6 START ddd A2", "6 QUOTA A",
        "7 FINISH ccc A1", "7 DONE ccc", "7 FINISH ddd A2", "7 DONE ddd",
        "12 START eee A1",
        "13 FINISH eee A1", "13 DONE eee",
        "END 13", "JOB aaa DONE 1 1 0", "JOB bbb DONE 1 1 0", "JOB ccc DONE 7 1 6", "JOB ddd DONE 7 1 6",
        "JOB eee DONE 13 1 12", "MACHINE A1 3 3", "MACHINE A2 2 2", "QUOTAS A 2 5",
    ]


def test_no_preemption_after_the_quota():
    # PRIORITY with preemption, 9 most urgent, q 2, w 6. low starts at 0 (count 1); mid preempts it at 1 (count 2,
    # QUOTA A). top, released at 2, is more urgent than mid but cannot preempt it in the window of ticks 0 to 5:
    # mid ends at 4, and nothing starts before 6, when top starts (count 1). low starts again at 7 with the tick it
    # had left (count 2, QUOTA A).
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", features={"quota": quota(2, 6)})
    workload = """
        RELEASE at=0 name=low prio=1 route=A2
        RELEASE at=1 name=mid prio=8 route=A3
        RELEASE at=2 name=top prio=9 route=A1
    """
    assert run(spec, workload) == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE mid", "1 QUEUE mid A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START mid A1", "1 QUOTA A",
        "2 RELEASE top", "2 QUEUE top A",
        "4 FINISH mid A1", "4 DONE mid",
        "6 START top A1",
        "7 FINISH top A1", "7 DONE top", "7 START low A1", "7 QUOTA A",
        "8 FINISH low A1", "8 DONE low",
        "END 8", "JOB low DONE 8 2 6", "JOB mid DONE 4 3 0", "JOB top DONE 7 1 4", "MACHINE A1 6 4",
        "QUOTAS A 2 4",
    ]


RESTART = """
    RELEASE at=0 name=low prio=1 route=A3
    RELEASE at=1 name=hig prio=9 route=A1
    RELEASE at=2 name=ccc prio=1 route=A1
"""
RESTART_HEAD = [
    "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
    "1 RELEASE hig", "1 QUEUE hig A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START hig A1",
    "2 FINISH hig A1", "2 DONE hig", "2 RELEASE ccc", "2 QUEUE ccc A", "2 START low A1",
]


def test_a_restart_counts_only_in_mode_all():
    # q 3, w 10. low starts at 0 (count 1), hig preempts it at 1 (count 2), and low, first in queue order among the
    # equally urgent low and ccc, starts again at 2 with its 2 ticks left and ends at 4.
    # ALL: the restart of low counts (3, QUOTA A at 2), so ccc waits for the window from 10.
    every = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                    features={"quota": quota(3, 10, "ALL")})
    assert run(every, RESTART) == RESTART_HEAD + [
        "2 QUOTA A",
        "4 FINISH low A1", "4 DONE low",
        "10 START ccc A1",
        "11 FINISH ccc A1", "11 DONE ccc",
        "END 11", "JOB low DONE 4 3 1", "JOB hig DONE 2 1 0", "JOB ccc DONE 11 1 8", "MACHINE A1 5 4",
        "QUOTAS A 1 4",
    ]
    # NEW: low did not move again after its preemption, so its restart is not counted; ccc starts at 4 and makes the
    # count 3.
    new = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                  features={"quota": quota(3, 10, "NEW")})
    assert run(new, RESTART) == RESTART_HEAD + [
        "4 FINISH low A1", "4 DONE low", "4 START ccc A1", "4 QUOTA A",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB low DONE 4 3 1", "JOB hig DONE 2 1 0", "JOB ccc DONE 5 1 2", "MACHINE A1 5 4",
        "QUOTAS A 1 3",
    ]


def test_a_new_move_counts_again_in_mode_new():
    # q 2, w 10, NEW. aaa takes A at 0 (count 1), ends at 1 and moves to A again for its second operation, entering
    # the queue behind bbb. bbb starts at 1 (count 2, QUOTA A), so aaa waits for the window from 10. Its START at 10
    # follows a new move, so it is counted: counted is 3, and reached stays 1 as the count of that window is 1.
    spec = spec_of(stations=(1,), features={"quota": quota(2, 10, "NEW")})
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1,A1
        RELEASE at=0 name=bbb prio=5 route=A1
    """
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START bbb A1", "1 QUOTA A",
        "2 FINISH bbb A1", "2 DONE bbb",
        "10 START aaa A1",
        "11 FINISH aaa A1", "11 DONE aaa",
        "END 11", "JOB aaa DONE 11 2 9", "JOB bbb DONE 2 1 1", "MACHINE A1 3 3", "QUOTAS A 1 3",
    ]


def test_quota_comes_after_the_setup_event():
    # Setups of 1 run step, also for a machine without a family. aaa starts at 0 with a setup (count 1), is set up at
    # 0, processed at 1 and ends at 2; bbb, of family 2, then starts with a setup, and QUOTA A comes after its SETUP.
    spec = spec_of(stations=(1,), features={"setups": {"ticks": 1, "first": True}, "quota": quota(2, 10)})
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1 fam=2
    """
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 SETUP A1 1",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1", "2 SETUP A1 2", "2 QUOTA A",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 2 1 0", "JOB bbb DONE 4 1 2", "MACHINE A1 2 2", "SETUPS A1 2 2", "QUOTAS A 1 2",
    ]


def test_smoke():
    smoke(["quota"])
    smoke(["quota", "pause", "recall", "breakdowns", "hold", "hotlots", "srpt", "setups", "warmup", "conwip",
           "reserve", "kanban", "inspection", "reroute", "alternates", "buffers"], n_specs=10)


def test_every_change_has_witnesses():
    found = witnessed_changes("quota")
    assert found.get("add", 0) >= 8, found
    assert found.get("A station can", 0) >= 6 and found.get("The windows of the start quotas", 0) >= 6, found
