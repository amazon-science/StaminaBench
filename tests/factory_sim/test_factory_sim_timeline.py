"""The machine timeline on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

RESTART = """
    RELEASE at=0 name=aaa prio=5 route=A2,A1,B1
    RELEASE at=5 name=bbb prio=5 route=B1
"""
# aaa is on A1 in ticks 0 and 1, ends A2 at 2, enters the queue of A again and starts on A1 at once (a START at 2),
# so A1 has aaa in ticks 0 to 2. aaa is on B1 in tick 3 and bbb in tick 5. The run has the ticks 0 to 5 (END 6).
RESTART_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
    "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START aaa A1",
    "3 FINISH aaa A1", "3 QUEUE aaa B", "3 START aaa B1",
    "4 FINISH aaa B1", "4 DONE aaa",
    "5 RELEASE bbb", "5 QUEUE bbb B", "5 START bbb B1",
    "6 FINISH bbb B1", "6 DONE bbb",
    "END 6", "JOB aaa DONE 4 4 0", "JOB bbb DONE 6 1 0", "MACHINE A1 3 2", "MACHINE B1 2 2",
]


def timeline_spec(gaps, cut, stopped="PROCESS", stations=(1, 1), **features):
    return spec_of(stations=stations, features={**features, "timeline": {"gaps": gaps, "cut": cut,
                                                                         "stopped": stopped}})


def test_gaps_shown_and_one_run_across_a_start():
    # TICKS: the ticks 0 to 2 of aaa on A1 are one run, also across its START at 2.
    out = run(timeline_spec("SHOW", "TICKS"), RESTART)
    assert out == RESTART_EVENTS + ["TIMELINE A1 aaa:0-2 -:3-5", "TIMELINE B1 -:0-2 aaa:3-3 -:4-4 bbb:5-5"]


def test_gaps_hidden_and_a_start_begins_a_run():
    # STARTS: the START of aaa on A1 at 2 begins a new run, although A1 had aaa in tick 1 too.
    out = run(timeline_spec("HIDE", "STARTS"), RESTART)
    assert out == RESTART_EVENTS + ["TIMELINE A1 aaa:0-1 aaa:2-2", "TIMELINE B1 aaa:3-3 bbb:5-5"]


SETUPS = """
    RELEASE at=0 name=aaa prio=5 route=A2,A1,B1
    RELEASE at=1 name=bbb prio=5 route=A1 fam=2
"""
SETUP_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
    "1 RELEASE bbb", "1 QUEUE bbb A",
    "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START bbb A1", "2 SETUP A1 2",
    "4 FINISH bbb A1", "4 DONE bbb", "4 START aaa A1", "4 SETUP A1 1",
    "6 FINISH aaa A1", "6 QUEUE aaa B", "6 START aaa B1",
    "7 FINISH aaa B1", "7 DONE aaa",
    "END 7", "JOB aaa DONE 7 4 2", "JOB bbb DONE 4 1 1", "MACHINE A1 4 3", "MACHINE B1 1 1",
    "SETUPS A1 1 2", "SETUPS B1 1 0",
]


def test_setup_ticks_are_gaps_when_only_processing_counts():
    # bbb (family 2) starts on A1 at 2 with a setup in run step 2, and aaa (family 1) at 4 with a setup in run step
    # 4: A1 processes no job in ticks 2 and 4. B1 needs no setup (no family yet, first False).
    spec = timeline_spec("SHOW", "TICKS", "PROCESS", setups={"ticks": 1, "first": False})
    assert run(spec, SETUPS) == SETUP_EVENTS + ["TIMELINE A1 aaa:0-1 -:2-2 bbb:3-3 -:4-4 aaa:5-5 -:6-6",
                                                "TIMELINE B1 -:0-5 aaa:6-6"]


def test_setup_ticks_belong_to_the_job_when_held_counts():
    spec = timeline_spec("SHOW", "TICKS", "HOLD", setups={"ticks": 1, "first": False})
    assert run(spec, SETUPS) == SETUP_EVENTS + ["TIMELINE A1 aaa:0-1 bbb:2-3 aaa:4-5 -:6-6",
                                                "TIMELINE B1 -:0-5 aaa:6-6"]


def test_down_machine_with_its_job_on_it():
    spec = timeline_spec("SHOW", "TICKS", "PROCESS", stations=(1,), breakdowns={"mode": "STAY"})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        DOWN at=1 machine=A1
        UP at=3 machine=A1
    """)
    # aaa stays on A1 while it is down, in run steps 1 and 2, and is not processed then.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 DOWN A1", "3 UP A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 0", "MACHINE A1 3 1", "DOWNTIME A1 1 2", "TIMELINE A1 aaa:0-0 -:1-2 aaa:3-4",
    ]


def test_timeline_smoke_and_witnesses():
    smoke(["timeline", "setups", "breakdowns", "buffers", "warmup"], n_specs=8, n_workloads=10)
    found = witnessed_changes("timeline", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The machine timeline", "In the machine timeline, a `START` of a job",
                "In the machine timeline, the consecutive ticks in which a machine had the same job"):
        if any(k.startswith(key) for k in found):
            assert sum(v for k, v in found.items() if k.startswith(key)) >= 3, found
    assert sum(v for k, v in found.items() if k.startswith("In the machine timeline")) >= 3, found
