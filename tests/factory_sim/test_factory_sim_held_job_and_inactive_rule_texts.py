"""The sentences of Defects, WIP log, Queue histogram and Queue alarms on a held job in a queue or on a machine render
only for the parameters of Hold under which such a job exists. A held job is never on a machine when a job on a machine
leaves it at once as it is held, and never in a queue when a queued job leaves its queue as it is held. The sections
Slack, Critical ratio, Work remaining and Operations remaining say that they have no effect while another rule is in
force. Each expected output is derived from the texts of the sections named in the comments."""

import itertools

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

NO_EFFECT = "While another rule is in force, this section has no effect."


def section(spec, title):
    return dict(spec_sections(spec))[title]


def hold(queued, busy):
    return {"queued": queued, "busy": busy, "free_to": "TAIL"}


HOLDS = list(itertools.product(("STAY", "LEAVE"), ("FINISH", "LEAVE")))


def test_defects_speaks_of_a_held_defective_job_only_when_a_held_job_ends_its_operation():
    for queued, busy in HOLDS:
        spec = spec_of(features={"hold": hold(queued, busy), "defects": {"every": 3, "count": "MACHINE",
                                                                         "queue": "HEAD"}})
        text = section(spec, "Defects")
        assert ("A held job (see Hold) whose operation is defective" in text) == (busy == "FINISH"), (queued, busy)
        assert "HELD" not in text if busy == "LEAVE" else "HELD" in text


def test_wip_log_names_the_places_of_a_held_job_that_exist():
    expected = {("STAY", "FINISH"): "in a queue, on a machine or waiting counts as queued, busy or waiting.",
                ("STAY", "LEAVE"): "in a queue or waiting counts as queued or waiting.",
                ("LEAVE", "FINISH"): "on a machine or waiting counts as busy or waiting.",
                ("LEAVE", "LEAVE"): "waiting counts as waiting."}
    for (queued, busy), tail in expected.items():
        spec = spec_of(features={"hold": hold(queued, busy),
                                 "wiplog": {"period": 3, "point": "RUN", "repeat": "ALWAYS"}})
        assert ("it counts as held only once it is in the state `HELD`, and a held job that is still " + tail
                in section(spec, "WIP log")), (queued, busy)


def test_histogram_and_alarm_name_the_places_of_a_held_job_that_exist():
    for (queued, busy), count in itertools.product(HOLDS, ("QUEUE", "LOAD")):
        spec = spec_of(features={"hold": hold(queued, busy), "histogram": {"count": count, "form": "FULL"},
                                 "alarm": {"level": 3, "clear": "BELOW", "count": count}})
        places = ((["in a queue"] if queued == "STAY" else [])
                  + (["on a machine"] if busy == "FINISH" and count == "LOAD" else []))
        where = " or ".join(places)
        nowhere = "in no queue and on no machine" if count == "LOAD" else "in no queue"
        histogram, alarm = section(spec, "Queue histogram"), section(spec, "Queue alarms")
        if places:
            assert (f"A held job counts as any other job while it is {where} (see Hold), and a job in the state "
                    f"`HELD` is {nowhere}." in histogram), (queued, busy, count)
            assert (f"so that it does not count; a held job counts while it is {where}." in alarm), (queued, busy,
                                                                                                    count)
        else:
            assert (f"A job in the state `HELD` is {nowhere} (see Hold), so that it does not count." in histogram), (
                queued, busy, count)
            assert ("A job in the state `HELD` is in no queue and on no machine (see Hold), so that it does not "
                    "count." in alarm), (queued, busy, count)
        if busy == "LEAVE" or count == "QUEUE":
            assert "a held job counts while it is in a queue or on a machine" not in alarm


def test_wip_log_of_a_held_job_that_leaves_its_machine_and_of_one_that_stays_in_its_queue():
    spec = spec_of(features={"hold": hold("STAY", "LEAVE"),
                             "wiplog": {"period": 3, "point": "RUN", "repeat": "ALWAYS"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A5
        RELEASE at=0 name=bb prio=5 route=A2
        HOLD at=1 name=aa
        HOLD at=1 name=bb
        FREE at=4 name=aa
        FREE at=9 name=bb
    """)
    # FIFO: aa starts at 0 and is processed in the run step of 0; the line of 0 has bb queued and aa busy. At 1 the
    # HOLD of aa takes it off A1 at once, without FINISH or PREEMPT, with its 4 ticks left (resume): it is in the
    # state HELD. bb stays in the queue, QUEUED, and the rule order leaves it out, so that nothing starts. The line of
    # 3 counts bb as queued and aa as held. At 4 the FREE of aa puts it at the tail of the queue of A, with its QUEUE
    # event, and it starts at once, the rule order leaving out bb: its 4 run steps 4 to 7 end it at 8. The line of 6
    # has bb queued and aa busy. At 9 the FREE of bb gives it back to the rule order without a QUEUE event, and it
    # starts; the line of 9 has bb busy and aa ended. bb ends at 11 (run steps 9 and 10). aa was processed in 5 run
    # steps and never waited in a queue at the end of a dispatch step; bb waited in its queue in the run steps 0 to 8,
    # also while it was held. A1 processed jobs in 7 run steps and has 3 START events.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1", "0 WIP 1 1 0 0 0",
        "1 HELD aa", "1 HELD bb",
        "3 WIP 1 0 0 1 0",
        "4 FREED aa", "4 QUEUE aa A", "4 START aa A1",
        "6 WIP 1 1 0 0 0",
        "8 FINISH aa A1", "8 DONE aa",
        "9 FREED bb", "9 START bb A1", "9 WIP 0 1 0 0 1",
        "11 FINISH bb A1", "11 DONE bb",
        "END 11", "JOB aa DONE 8 5 0", "JOB bb DONE 11 2 9", "MACHINE A1 7 3", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]


def test_the_four_rule_sections_say_they_have_no_effect_under_another_rule():
    due = {"preempt": False, "ties": "QUEUE"}
    for slack, critratio, workrules in itertools.product((False, True), repeat=3):
        names = ([] if not slack else ["slack"]) + ([] if not critratio else ["critratio"]) + (
            [] if not workrules else ["workrules"])
        for rule in ("PRIORITY", "FIFO"):
            features = {"duedates": due, **{name: {} for name in names}, "opsrules": {}}
            spec = spec_of(rule=rule, features=features)
            assert f"(see Dispatching rule). {NO_EFFECT} The operations remaining" in section(
                spec, "Operations remaining")
            titles = {"slack": "Slack", "critratio": "Critical ratio", "workrules": "Work remaining"}
            home = names[0] if names else None
            for name in names:
                text = section(spec, titles[name])
                readers = [titles[n] for n in names if n != name]
                if name == home and readers:
                    sections = (f"the section {readers[0]}" if len(readers) == 1 else
                                f"the sections {readers[0]} and {readers[1]}")
                    assert ("(see Dispatching rule). While another rule is in force, this section has no effect, "
                            f"except that the rules of {sections} also read the work remaining that it defines."
                            in text), names
                else:
                    assert f"(see Dispatching rule). {NO_EFFECT}" in text, (names, name)
