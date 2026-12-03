"""Pause on hand-checked workloads: the commands and their failures, the two modes, the end of a pause by itself and a
PAUSE of a paused station by both repeat rules, no preemption at a paused station, the IDLE machine choice after a
RESUMED event, and a setup and the utilization state paused."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def pause(mode="STOP", ticks=4, repeat="FAIL"):
    return {"mode": mode, "ticks": ticks, "repeat": repeat}


COMMANDS = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=0 name=bbb prio=5 route=A1
    PAUSE at=1 station=A
    PAUSE at=2 station=A
    PAUSE at=2 station=D
    RESUME at=2 station=B
    RESUME at=3 station=A
"""
HEAD = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 PAUSED A",
        "2 PAUSE_FAILED A", "2 PAUSE_FAILED D", "2 RESUME_FAILED B"]


def test_commands_failures_and_the_two_modes():
    # aaa starts on A1 at 0 and has 2 ticks left after the run step of 0. A is paused at 1. At 2 the PAUSE of A
    # fails (paused), the PAUSE of D fails (no station D) and the RESUME of B fails (not paused). The RESUME of A at
    # 3 ends the pause; the paused run steps of A are those of 1 and 2.
    # STOP: aaa is not processed at 1 and 2, so it has its last ticks at 3 and 4 and ends at 5; bbb starts then.
    stop = spec_of(stations=(1, 1), features={"pause": pause("STOP")})
    assert run(stop, COMMANDS) == HEAD + [
        "3 RESUMED A",
        "5 FINISH aaa A1", "5 DONE aaa", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 5 3 0", "JOB bbb DONE 6 1 5", "MACHINE A1 4 2", "MACHINE B1 0 0",
        "PAUSES A 1 2", "PAUSES B 0 0",
    ]
    # GO: aaa is processed at 1 and 2 and ends in the completion step of 3, before the RESUME of the commands step;
    # bbb can start only once A is resumed, in the dispatch step of 3.
    go = spec_of(stations=(1, 1), features={"pause": pause("GO")})
    assert run(go, COMMANDS) == HEAD + [
        "3 FINISH aaa A1", "3 DONE aaa", "3 RESUMED A", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 1 3", "MACHINE A1 4 2", "MACHINE B1 0 0",
        "PAUSES A 1 2", "PAUSES B 0 0",
    ]


ENDS = """
    RELEASE at=0 name=aaa prio=5 route=A2
    PAUSE at=0 station=B
    PAUSE at=0 station=A
    PAUSE at=2 station=C
    PAUSE at=3 station=C
"""


def test_a_pause_ends_by_itself_and_a_second_pause():
    # With 4 ticks, the pauses of A and B that begin at 0 end at the start of 4, in the order of the station letters
    # whatever the order of their commands; aaa waits in the queue of A from 0 to 3, starts at 4 and ends at 6, which
    # ends the simulation. C is paused at 2.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 PAUSED B", "0 PAUSED A", "2 PAUSED C"]
    tail = ["4 RESUMED A", "4 RESUMED B", "4 START aaa A1"]
    report = ["JOB aaa DONE 6 2 4", "MACHINE A1 2 1", "MACHINE B1 0 0", "MACHINE C1 0 0", "PAUSES A 1 4",
              "PAUSES B 1 4"]
    # FAIL: the PAUSE of C at 3 fails, and the pause of C ends at the start of 6, before the completion step of the
    # tick at which the simulation ends. C was paused in the run steps of 2 to 5.
    fail = spec_of(stations=(1, 1, 1), features={"pause": pause("STOP", 4, "FAIL")})
    assert run(fail, ENDS) == head + ["3 PAUSE_FAILED C"] + tail + [
        "6 RESUMED C", "6 FINISH aaa A1", "6 DONE aaa", "END 6"] + report + ["PAUSES C 1 4"]
    # EXTEND: the PAUSE of C at 3 begins its pause again, which would end at 7: the simulation ends at 6 without a
    # RESUMED for C, and C has two PAUSED events.
    extend = spec_of(stations=(1, 1, 1), features={"pause": pause("STOP", 4, "EXTEND")})
    assert run(extend, ENDS) == head + ["3 PAUSED C"] + tail + [
        "6 FINISH aaa A1", "6 DONE aaa", "END 6"] + report + ["PAUSES C 2 4"]


def test_no_preemption_at_a_paused_station():
    # PRIORITY with preemption, 9 most urgent. low starts on A1 at 0. hig, released at 1 while A is paused, cannot
    # preempt low before the RESUME at 3; then it preempts low, which enters the queue at its tail with 1 tick left
    # (GO: low was processed at 0, 1 and 2), and low starts again at 4 once hig ended.
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", features={"pause": pause("GO")})
    workload = """
        RELEASE at=0 name=low prio=1 route=A4
        PAUSE at=1 station=A
        RELEASE at=1 name=hig prio=9 route=A1
        RESUME at=3 station=A
    """
    assert run(spec, workload) == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 PAUSED A", "1 RELEASE hig", "1 QUEUE hig A",
        "3 RESUMED A", "3 PREEMPT low A1", "3 QUEUE low A", "3 START hig A1",
        "4 FINISH hig A1", "4 DONE hig", "4 START low A1",
        "5 FINISH low A1", "5 DONE low",
        "END 5", "JOB low DONE 5 4 1", "JOB hig DONE 4 1 2", "MACHINE A1 5 3", "PAUSES A 1 2",
    ]


def test_resumed_counts_as_the_idle_tick_for_the_idle_choice():
    # IDLE machine choice. aaa takes A1 and bbb A2 at 0; bbb leaves A2 at 1 and aaa leaves A1 at 3, so A2 has been
    # idle the longest. The RESUMED event of 6 counts as the tick at which the last jobs of both machines left them,
    # so they are idle since the same tick and ccc takes A1, the first in machine order.
    spec = spec_of(stations=(2,), machine_pick="IDLE", features={"pause": pause("STOP")})
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1
        PAUSE at=4 station=A
        RELEASE at=5 name=ccc prio=5 route=A1
        RESUME at=6 station=A
    """
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH bbb A2", "1 DONE bbb",
        "3 FINISH aaa A1", "3 DONE aaa",
        "4 PAUSED A",
        "5 RELEASE ccc", "5 QUEUE ccc A",
        "6 RESUMED A", "6 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 3 3 0", "JOB bbb DONE 1 1 0", "JOB ccc DONE 7 1 1", "MACHINE A1 4 2",
        "MACHINE A2 1 1", "PAUSES A 1 2",
    ]


def test_a_setup_goes_on_and_the_machine_is_paused():
    # Setups of 2 run steps, also for a machine without a family. aaa starts on A1 at 0 with a setup, which takes the
    # run steps of 0 and 1: the pause from 1 does not stop it. aaa is then not processed in the run steps of 2, 3 and
    # 4; the pause ends at the start of 5, and aaa is processed at 5 and 6. Utilization: busy 2, setup 2, paused 3,
    # idle 0.
    spec = spec_of(stations=(1,), features={"setups": {"ticks": 2, "first": True}, "utilization": {"unit": "TICKS"},
                                            "pause": pause("STOP", 4)})
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A2
        PAUSE at=1 station=A
    """
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1",
        "1 PAUSED A",
        "5 RESUMED A",
        "7 FINISH aaa A1", "7 DONE aaa",
        "END 7", "JOB aaa DONE 7 2 0", "MACHINE A1 2 1", "SETUPS A1 1 1", "UTIL A1 2 2 3 0", "PAUSES A 1 4",
    ]


def test_smoke():
    smoke(["pause"])
    smoke(["pause", "setups", "warmup", "breakdowns", "shifts", "maintenance", "utilization", "timeline", "trace",
           "costs", "operators", "energy", "reserve", "kanban", "recall", "hotlots", "srpt"], n_specs=10)


def test_every_change_has_witnesses():
    found = witnessed_changes("pause")
    assert found.get("add", 0) >= 8, found
    assert len(found) == 4 and min(found.values()) >= 6, found
