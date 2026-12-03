"""Hand-checked workloads and texts for Curing racks, Pause, Pinning, Gather points and Queue alarms. Wait statistics
and Cure boost have no `WAIT <job> RACK` sentence when the curing rack has no rack queue. Pause names the sections that
read whether a machine processes its job. In Pinning, a paused station and a station at its quota have no idle machine.
The group order of Gather points is set at the `GATHERED` or `DISBANDED` event. Queue alarms take the levels 2 to 4, and
their focused workloads crowd one station. Each expected output is derived from the texts of the sections named in the
comments."""

import random

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections
from staminabench.benchmarks.factory_sim.engine import run_workload
from staminabench.benchmarks.factory_sim.features import BY_NAME
from staminabench.benchmarks.factory_sim.features.alarm import crowd_station
from staminabench.benchmarks.factory_sim.features.outsourcing import hot_station
from staminabench.benchmarks.factory_sim.sessions import generate_workload


def section(spec, title):
    return dict(spec_sections(spec))[title]


def racks(full):
    return {"slots": 1, "order": "FIFO", "full": full}


def test_no_rack_wait_sentences_when_a_job_cures_without_a_slot():
    features = {"racks": racks("FLOOR"), "cureboost": {"levels": 1, "waits": "CURE", "until": "START"},
                "waitstats": {"count": "EVENTS", "ticks": "TOTAL"}}
    floor = spec_of(stations=(1, 1), features=features)
    for title in ("Wait statistics", "Cure boost"):
        assert "RACK" not in section(floor, title) and "slot" not in section(floor, title), title
    wait = spec_of(stations=(1, 1), features=dict(features, racks=racks("WAIT")))
    assert "`WAIT <job> RACK`" in section(wait, "Wait statistics")
    assert "A job that waited for a slot of the curing rack" in section(wait, "Cure boost")


def test_wait_statistics_of_a_cure_without_a_slot():
    spec = spec_of(stations=(1, 1), features={"racks": racks("FLOOR"),
                                              "waitstats": {"count": "EVENTS", "ticks": "TOTAL"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A1,W2,A1
        RELEASE at=0 name=bb prio=5 route=A1,W2,A1
    """)
    # aa ends A1 at 1 and takes the free slot: WAIT CURE, its wait ends at 3. bb ends A1 at 2, finds no free slot and
    # cures without one for 2 x 2 ticks: WAIT CURE, its wait ends at 6 (Curing racks). Each job has one wait, for its
    # WAIT CURE event: aa's has the run steps of 1 and 2, bb's those of 2 to 5, so the total is 6 (Wait statistics).
    # One W step found no free slot, and the slot is free at the end.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "1 FINISH aa A1", "1 WAIT aa CURE", "1 START bb A1",
        "2 FINISH bb A1", "2 WAIT bb CURE",
        "3 WAKE aa", "3 QUEUE aa A", "3 START aa A1",
        "4 FINISH aa A1", "4 DONE aa",
        "6 WAKE bb", "6 QUEUE bb A", "6 START bb A1",
        "7 FINISH bb A1", "7 DONE bb",
        "END 7", "JOB aa DONE 4 2 0", "JOB bb DONE 7 2 1", "MACHINE A1 4 4", "MACHINE B1 0 0",
        "RACKS 1 1", "WAITS CURE 2 6",
    ]


def test_a_cure_without_a_slot_boosts_the_job():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features={
        "racks": racks("FLOOR"), "cureboost": {"levels": 1, "waits": "CURE", "until": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A1,W2,A1
        RELEASE at=0 name=bb prio=5 route=A1,W1,A1
        RELEASE at=0 name=cc prio=5 route=A4
        RELEASE at=3 name=dd prio=5 route=A1
    """)
    # All priorities are 5; ties go by queue order. aa takes the slot at 1 and wakes at 3. bb finds no free slot at 2
    # and cures without one for 2 ticks: it wakes at 4. Both wake at the end of a cure, their last WAIT has the reason
    # CURE, so both are boosted to 6 (Cure boost). cc holds A1 from 2 to 6. At 6 the queue holds aa (6), dd (5) and
    # bb (6): aa starts (its boost ends), and at 7 bb, still boosted, starts before dd, which entered the queue first.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE cc", "0 QUEUE cc A",
        "0 START aa A1",
        "1 FINISH aa A1", "1 WAIT aa CURE", "1 START bb A1",
        "2 FINISH bb A1", "2 WAIT bb CURE", "2 START cc A1",
        "3 WAKE aa", "3 QUEUE aa A", "3 RELEASE dd", "3 QUEUE dd A",
        "4 WAKE bb", "4 QUEUE bb A",
        "6 FINISH cc A1", "6 DONE cc", "6 START aa A1",
        "7 FINISH aa A1", "7 DONE aa", "7 START bb A1",
        "8 FINISH bb A1", "8 DONE bb", "8 START dd A1",
        "9 FINISH dd A1", "9 DONE dd",
        "END 9", "JOB aa DONE 7 2 3", "JOB bb DONE 8 2 4", "JOB cc DONE 6 4 2", "JOB dd DONE 9 1 5",
        "MACHINE A1 9 6", "MACHINE B1 0 0", "RACKS 1 1",
    ]


def pause_readers(features):
    spec = spec_of(stations=(1, 1), features=dict(features, pause={"mode": "STOP", "ticks": 4, "repeat": "FAIL"}))
    text = section(spec, "Pause")
    return text.split("whether the work time of a job grows")[1].split(".")[0]


def test_pause_names_only_the_sections_that_read_whether_a_machine_processes_its_job():
    readers = {"speeds": {"fast": "FIRST", "rate": 2},
               "costs": {"rates": [1, 2, 3], "wait": 1, "charge": "HELD", "scope": "ALL"},
               "timeline": {"gaps": "SHOW", "cut": "STARTS", "stopped": "HOLD"},
               "trace": {"until": "END", "follow": False, "mode": "HELD"}}
    whole = {"count": 2, "mode": "WHOLE", "load": 1, "pick": "LOWEST"}
    assert pause_readers(dict(readers, operators=whole)) == ", such as those of Speeds"
    assert pause_readers({"operators": whole}) == ""
    processed = {"speeds": readers["speeds"], "costs": dict(readers["costs"], charge="PROCESSED"),
                 "timeline": dict(readers["timeline"], stopped="PROCESS"),
                 "trace": dict(readers["trace"], mode="PROCESSED"), "operators": dict(whole, mode="LOAD")}
    assert pause_readers(processed) == ", such as those of Operators, Speeds, Costs, Machine timeline and Trace"


def test_an_operator_that_stays_for_the_whole_operation_counts_the_paused_run_steps():
    spec = spec_of(stations=(1, 1), features={"operators": {"count": 2, "mode": "WHOLE", "load": 1, "pick": "LOWEST"},
                                              "pause": {"mode": "STOP", "ticks": 4, "repeat": "FAIL"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A3
        PAUSE at=1 station=A
        RESUME at=3 station=A
    """)
    # aa starts on A1 at 0 and takes operator 1, which stays with it until it leaves the machine (Operators). A is
    # paused in the run steps of 1 and 2, in which aa is not processed (Pause), so aa ends A3 at 5. The operator was
    # with aa in the run steps of 0 to 4: 5 ticks.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1", "1 PAUSED A", "3 RESUMED A",
        "5 FINISH aa A1", "5 DONE aa",
        "END 5", "JOB aa DONE 5 3 0", "MACHINE A1 3 1", "MACHINE B1 0 0",
        "OPERATOR 1 1 5", "OPERATOR 2 0 0", "PAUSES A 1 2", "PAUSES B 0 0",
    ]


def test_a_job_on_a_paused_machine_pays_the_waiting_cost():
    spec = spec_of(stations=(1, 1), features={
        "costs": {"rates": [1, 2, 3], "wait": 1, "charge": "PROCESSED", "scope": "ALL"},
        "pause": {"mode": "STOP", "ticks": 4, "repeat": "FAIL"}})
    assert ("This holds whatever the state of the job: `QUEUED`, `WAITING` or `BUSY` on a machine that does not "
            "charge it in that run step.") in section(spec, "Costs")
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A3
        PAUSE at=1 station=A
        RESUME at=3 station=A
    """)
    # A1 processes aa in the run steps of 0, 3 and 4 and charges it 1 each time. In the paused run steps of 1 and 2,
    # no machine charges aa, so it pays the waiting cost of 1 (Costs, Pause): its cost is 3 + 2 = 5.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1", "1 PAUSED A", "3 RESUMED A",
        "5 FINISH aa A1", "5 DONE aa",
        "END 5", "JOB aa DONE 5 3 0 5", "MACHINE A1 3 1", "MACHINE B1 0 0", "COSTS 5 3 2",
        "PAUSES A 1 2", "PAUSES B 0 0",
    ]


def test_pinning_lists_a_paused_station_and_a_station_at_its_quota():
    spec = spec_of(stations=(2, 1), features={"breakdowns": {"mode": "STAY"},
                                              "pause": {"mode": "STOP", "ticks": 4, "repeat": "FAIL"},
                                              "quota": {"q": 1, "w": 5, "mode": "ALL"},
                                              "pinning": {"missing": "ANY", "mode": "PREFER"}})
    assert ("it does not count as idle when it is down (see Breakdowns), its station is paused (see Pause) or its "
            "station has reached its quota (see Start quotas).") in section(spec, "Pinning")


def test_pinned_job_waits_while_its_station_is_at_its_quota():
    spec = spec_of(stations=(2, 1), features={"quota": {"q": 1, "w": 5, "mode": "ALL"},
                                              "pinning": {"missing": "ANY", "mode": "PREFER"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A4
        RELEASE at=0 name=bb prio=5 route=B1,U1,A1
    """)
    # At 0 aa starts on A1 and bb on B1: each station reaches its quota of 1 start in the window of ticks 0 to 4. bb
    # enters the queue of A at 1, pinned to A1. A1 holds aa until 4, and A2 does not count as idle, as its station has
    # reached its quota (Pinning, Start quotas), so bb cannot start on it although the pin allows it while A1 holds a
    # job. At 5 the next window begins: A1 counts as idle, so bb can start only on it.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1", "0 QUOTA A",
        "0 START bb B1", "0 QUOTA B",
        "1 FINISH bb B1", "1 PIN bb 1", "1 QUEUE bb A",
        "4 FINISH aa A1", "4 DONE aa",
        "5 START bb A1", "5 QUOTA A",
        "6 FINISH bb A1", "6 DONE bb",
        "END 6", "JOB aa DONE 4 4 0", "JOB bb DONE 6 2 4", "MACHINE A1 5 2", "MACHINE A2 0 0", "MACHINE B1 1 1",
        "QUOTAS A 2 2", "QUOTAS B 1 1", "PINS A1 1", "PINS A2 0", "PINS B1 0",
    ]


def test_group_order_uses_the_effective_priorities_at_the_gathered_event():
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False, urgent="HIGH", features={
        "fixtures": {"counts": [1, 1], "handoff": "FIFO"}, "fixinherit": {"mode": "MOST", "reach": "DIRECT"},
        "gather": {"sizes": [3, 2], "order": "PRIORITY", "leftover": "GO"}})
    assert ("The group order is set once, at that event: it does not change while the jobs of the group go on one "
            "after another") in section(spec, "Gather points")
    out = run(spec, """
        RELEASE at=0 name=cc prio=2 route=A1,F1,A1,G1,B1,R1,B1
        RELEASE at=2 name=bb prio=4 route=A1,G1,B1
        RELEASE at=3 name=ww prio=9 route=B1,F1,B1
        RELEASE at=4 name=aa prio=3 route=A1,G1,B1
    """)
    # cc takes fixture 1 at 1 and waits at gather point 1 from 2, bb from 3. ww waits for fixture 1 from 4, so cc
    # inherits 9 (Fixture inheritance). aa completes the group at 5: at the GATHERED event the effective priorities
    # are cc 9, bb 4 and aa 3, so cc goes on first, although its priority was 2 when it arrived. cc returns fixture 1
    # at 6: ww takes it and goes on before cc does (Jobs). cc inherits 7 levels in the run steps of 4 and 5.
    assert out == [
        "0 RELEASE cc", "0 QUEUE cc A", "0 START cc A1",
        "1 FINISH cc A1", "1 TAKE cc 1", "1 QUEUE cc A", "1 START cc A1",
        "2 FINISH cc A1", "2 WAIT cc GATHER", "2 RELEASE bb", "2 QUEUE bb A", "2 START bb A1",
        "3 FINISH bb A1", "3 WAIT bb GATHER", "3 RELEASE ww", "3 QUEUE ww B", "3 START ww B1",
        "4 FINISH ww B1", "4 WAIT ww FIXTURE", "4 RELEASE aa", "4 QUEUE aa A", "4 START aa A1",
        "5 FINISH aa A1", "5 GATHERED aa 1", "5 WAKE cc", "5 QUEUE cc B", "5 WAKE bb", "5 QUEUE bb B",
        "5 QUEUE aa B", "5 START cc B1",
        "6 FINISH cc B1", "6 RETURN cc 1", "6 TAKE ww 1", "6 WAKE ww", "6 QUEUE ww B", "6 QUEUE cc B",
        "6 START bb B1",
        "7 FINISH bb B1", "7 DONE bb", "7 START aa B1",
        "8 FINISH aa B1", "8 DONE aa", "8 START ww B1",
        "9 FINISH ww B1", "9 DONE ww", "9 RETURN ww 1", "9 START cc B1",
        "10 FINISH cc B1", "10 DONE cc",
        "END 10", "JOB cc DONE 10 4 3 14", "JOB bb DONE 7 2 1 0", "JOB ww DONE 9 2 2 0", "JOB aa DONE 8 2 2 0",
        "MACHINE A1 4 4", "MACHINE B1 6 6", "FIXTURE 1 1 0", "FIXTURE 2 1 0", "GATHER 1 0 1", "GATHER 2 0 0",
    ]


ONE = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A1
    RELEASE at=0 name=ddd prio=5 route=A1
"""


def test_alarm_levels_from_2_to_4():
    d = BY_NAME["alarm"]
    spec = spec_of(stations=(1, 1))
    rnd = random.Random(0)
    assert {d.sample_params(spec, rnd)["level"] for _ in range(60)} == {2, 3, 4}
    p = {"level": 2, "clear": "EMPTY", "count": "QUEUE"}
    assert [c.value for c in d.param_changes(spec, p, rnd) if c.key == "level"] == [3]
    assert [c.value for c in d.param_changes(spec, dict(p, level=4), rnd) if c.key == "level"] == [3]
    assert ("So an alarm that is on stays on while the alarm length of the station is 1, and an alarm that is off "
            "stays off then.") in section(spec_of(stations=(1, 1), features={"alarm": p}), "Queue alarms")
    # One machine, level 2. The queue of A holds 3 jobs after the dispatch steps of 0 and 1, 2 after that of 2, 1 after
    # that of 3 and 0 after that of 4. EMPTY: on at 0 with 3, it stays on with 2 and 1 and goes off at 4 with 0.
    # BELOW: it goes off at 3, with 1, which is less than 2.
    assert alarm_lines(p) == ["0 ALARM A 3", "4 CLEAR A 0", "ALARMS A 1 4"]
    assert alarm_lines(dict(p, clear="BELOW")) == ["0 ALARM A 3", "3 CLEAR A 1", "ALARMS A 1 3"]


def alarm_lines(p):
    out = run(spec_of(stations=(1,), features={"alarm": p}), ONE)
    return [line for line in out if "ALARM" in line or "CLEAR" in line]


def crowded_spec(count, level):
    return spec_of(stations=(2, 1, 2), rule="FIFO", preempt=False, transfer=1, features={
        "buffers": {"caps": [3, 1, 1], "order": "FIFO"}, "alternates": {"alt": ["C", "C", "A"], "extra": True},
        "outsourcing": {"extra": 1, "limit": 2, "pick": "LEAST"},
        "alarm": {"level": level, "clear": "EMPTY", "count": count}})


def test_focused_workloads_crowd_one_station():
    # With the buffers 3, 1 and 1 and the alternates C, C and A: for the queue alone, the hot station of Outsourcing
    # (C, whose alternate A has the largest buffer); with the machines, the station with the largest buffer (A).
    assert crowd_station(crowded_spec("QUEUE", 2), "QUEUE") == hot_station(crowded_spec("QUEUE", 2)) == "C"
    assert crowd_station(crowded_spec("LOAD", 2), "LOAD") == "A"
    rnd = random.Random(1)
    for count, hot in (("QUEUE", "C"), ("LOAD", "A")):
        spec = crowded_spec(count, 2)
        ops = [token[0] for _ in range(40) for line in generate_workload(spec, rnd, ("alarm",))
               if line.startswith("RELEASE") for key in line.split() if key.startswith("route=")
               for token in key[6:].split(",") if token[0] in "ABC"]
        assert ops.count(hot) > 0.6 * len(ops), (count, ops.count(hot), len(ops))


def test_alarms_go_on_in_many_focused_workloads_of_a_crowded_factory():
    # Buffers, alternates and an outsourcing limit of 2 keep the queues short: a job that moves never makes a queue
    # longer than 2, so that with the queue alone only level 2 can be reached. Without the crowded routes, 200
    # workloads gave 16% with QUEUE and level 2, 75% with LOAD and level 3 and 9% with LOAD and level 4; with them,
    # 44%, 98% and 39%.
    rnd = random.Random(2)
    for count, level, share in (("QUEUE", 2, 0.3), ("LOAD", 2, 0.9), ("LOAD", 3, 0.8), ("LOAD", 4, 0.2)):
        spec = crowded_spec(count, level)
        hits = sum(any(line.split()[1:2] == ["ALARM"] for line in run_workload(spec.to_dict(), workload))
                   for workload in (generate_workload(spec, rnd, ("alarm",)) for _ in range(60)))
        assert hits >= share * 60, (count, level, hits)
