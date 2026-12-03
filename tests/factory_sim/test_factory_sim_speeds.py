"""Speeds on hand-checked workloads: a fast machine, a preemption that keeps the progress, setup and warmup run
steps on a fast machine."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_fast_second_machine():
    spec = spec_of(stations=(2,), features={"speeds": {"fast": "SECOND", "rate": 2}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A5
        RELEASE at=0 name=bbb prio=5 route=A5
    """)
    # bbb on the fast A2 has 3, 1 and 0 ticks left after the run steps of 0, 1 and 2 (the last one takes off only
    # the 1 tick left) and ends at 3; aaa on A1 ends at 5. Work and busy times count run steps: 3 for bbb.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "3 FINISH bbb A2", "3 DONE bbb",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 5 0", "JOB bbb DONE 3 3 0", "MACHINE A1 5 1", "MACHINE A2 3 1",
        "SPEED A1 1 5", "SPEED A2 2 5",
    ]


def test_preempted_on_a_fast_machine_keeps_its_ticks_left():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="HEAD", resume=True,
                   features={"speeds": {"fast": "LAST", "rate": 3}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=1 route=A7
        RELEASE at=1 name=top prio=9 route=A1
    """)
    # A2 is the last machine of A and takes 3 ticks per run step. bbb has 4 left after the run step of 0; top
    # preempts it at 1 (bbb is the least urgent) and ends at 2 (its 1 tick on A2). bbb keeps its 4 ticks left and
    # starts again on A1 at 2, where it needs 4 run steps: it ends at 6.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT bbb A2", "1 QUEUE bbb A", "1 START top A2",
        "2 FINISH aaa A1", "2 DONE aaa", "2 FINISH top A2", "2 DONE top", "2 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 2 2 0", "JOB bbb DONE 6 5 1", "JOB top DONE 2 1 0", "MACHINE A1 6 2",
        "MACHINE A2 2 2", "SPEED A1 1 6", "SPEED A2 3 4",
    ]


def test_preempted_on_a_fast_machine_loses_its_progress():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="HEAD", resume=False,
                   features={"speeds": {"fast": "SECOND", "rate": 2}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=1 route=A6
        RELEASE at=1 name=top prio=9 route=A1
    """)
    # bbb on the fast A2 has 4 ticks left after the run step of 0. top preempts it at 1 and has none left after the
    # run step of 1 (2 off, but only 1 left). bbb gets all its 6 ticks again and starts on A2 when top ends at 2:
    # 4, 2 and 0 left after the run steps of 2, 3 and 4, so it ends at 5. A2 processed 2 + 1 + 6 = 9 ticks.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT bbb A2", "1 QUEUE bbb A", "1 START top A2",
        "2 FINISH top A2", "2 DONE top", "2 START bbb A2",
        "3 FINISH aaa A1", "3 DONE aaa",
        "5 FINISH bbb A2", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 4 1", "JOB top DONE 2 1 0", "MACHINE A1 3 1",
        "MACHINE A2 5 3", "SPEED A1 1 3", "SPEED A2 2 9",
    ]


def test_setup_and_warmup_take_nothing_off_on_a_fast_machine():
    spec = spec_of(stations=(1,), features={
        "setups": {"ticks": 1, "first": True},
        "warmup": {"idle": 3, "ticks": 1, "cold": False, "with_setup": "AFTER"},
        "speeds": {"fast": "FIRST", "rate": 2}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=6 name=bbb prio=5 route=A4 fam=2
    """)
    # aaa needs a setup at 0 (a machine without a family needs one) and no warmup (idle time 0): the setup takes the
    # run step of 0, then A1 takes 2 and 1 ticks off at 1 and 2, and aaa ends at 3. bbb starts at 6 after an idle
    # time of 3: SETUP (run step 6), WARMUP (run step 7), then 2 ticks off at 8 and 9, and it ends at 10.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1",
        "3 FINISH aaa A1", "3 DONE aaa",
        "6 RELEASE bbb", "6 QUEUE bbb A", "6 START bbb A1", "6 SETUP A1 2", "6 WARMUP A1",
        "10 FINISH bbb A1", "10 DONE bbb",
        "END 10", "JOB aaa DONE 3 2 0", "JOB bbb DONE 10 2 0", "MACHINE A1 4 2", "SETUPS A1 2 2", "WARMUPS A1 1",
        "SPEED A1 2 7",
    ]


def test_speeds_smoke_and_witnesses():
    smoke(["speeds"], n_specs=8, n_workloads=10)
    smoke(["speeds", "setups", "warmup", "cancel", "fixtures"], n_specs=8, n_workloads=10, seed=2)
    found = witnessed_changes("speeds", n_specs=8)
    assert found.get("add", 0) >= 7, found
    for key in ("The fast machines are", "A fast machine"):
        assert found.get(key, 0) >= 6, (key, found)
