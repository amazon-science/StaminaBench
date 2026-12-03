"""Pause (see engine/features/pause.py)."""

from staminabench.benchmarks.factory_sim.engine.core_names import STATION_LETTERS
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list, ticks_text

MODES = ("STOP", "GO")  # whether the jobs on the machines of a paused station are not processed, or are
REPEATS = ("FAIL", "EXTEND")  # what a PAUSE command does at a paused station
TICKS = (4, 5, 6, 7, 8)

REPEAT_SUMMARIES = {
    "FAIL": "fails",
    "EXTEND": "begins the pause of the station again",
}


def readers(spec) -> list:
    """The titles of the other sections whose rules, with the parameters in force, read whether a machine processes
    its job in a run step: an operator that stays for the whole operation, a charge for every run step on a machine,
    a timeline and a trace of the jobs on the machines do not."""
    def has(name, key, value):
        return spec.has(name) and spec.param(name, key) == value

    return [title for title, on in (("Operators", has("operators", "mode", "LOAD")),
                                    ("Preemption guard", spec.has("preemptguard")),
                                    ("Speeds", spec.has("speeds")),
                                    ("Costs", has("costs", "charge", "PROCESSED")),
                                    ("Machine timeline", has("timeline", "stopped", "PROCESS")),
                                    ("Trace", has("trace", "mode", "PROCESSED"))) if on]


GOES_ON = {
    ("setups",): ("A pause does not stop a setup: in a run step in which the setup of a machine of a paused station "
                  "is not done, the machine is set up as the Setups section says, and the job is not processed."),
    ("warmup",): ("A pause does not stop a warmup: in a run step in which the warmup of a machine of a paused station "
                  "is not done, the machine warms up as the Warmup section says, and the job is not processed."),
    ("setups", "warmup"): ("A pause does not stop a setup or a warmup: in a run step in which the setup or the warmup "
                           "of a machine of a paused station is not done, the machine is set up or warms up as the "
                           "Setups and Warmup sections say, and the job is not processed."),
}


class PauseDef(FeatureDef):
    NAME = "pause"
    TITLE = "Pause"
    ADDED = "Stations can now be paused and resumed, with the new commands PAUSE and RESUME"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "ticks": rnd.choice(TICKS), "repeat": rnd.choice(REPEATS)}

    def param_changes(self, spec, p, rnd):
        ticks = rnd.choice([v for v in TICKS if v != p["ticks"]])
        repeat = "EXTEND" if p["repeat"] == "FAIL" else "FAIL"
        return [
            ParamChange("mode", "GO" if p["mode"] == "STOP" else "STOP",
                        "The jobs on the machines of a paused station are now processed" if p["mode"] == "STOP" else
                        "The jobs on the machines of a paused station are now not processed"),
            ParamChange("ticks", ticks, f"A pause that no RESUME command ends now ends by itself after "
                                        f"{ticks_text(ticks)} instead of {ticks_text(p['ticks'])}"),
            ParamChange("repeat", repeat, f"A PAUSE command for a station that is paused now "
                                          f"{REPEAT_SUMMARIES[repeat]}, instead of {REPEAT_SUMMARIES[p['repeat']]}"),
        ]

    def section(self, spec, p):
        n = p["ticks"]
        if p["repeat"] == "FAIL":
            pause = ("A PAUSE command names a station. When the factory has no station of that letter, or the station "
                     "is paused, the simulator writes `PAUSE_FAILED <station>`, with the letter that the command gives, "
                     "and nothing else happens. Otherwise, the simulator writes `PAUSED <station>`, and the station is "
                     "paused from then on: its pause begins.")
        else:
            pause = ("A PAUSE command names a station. When the factory has no station of that letter, the simulator "
                     "writes `PAUSE_FAILED <station>`, with the letter that the command gives, and nothing else "
                     "happens. Otherwise, the simulator writes `PAUSED <station>`, and the station is paused from then "
                     "on: its pause begins. When the station is paused already, its pause begins again at the tick of "
                     "this command, and the pause that was in force no longer ends by itself.")
        parts = [
            "Every station is paused or not, and at tick 0 no station is paused. A PAUSE command pauses a station, "
            "and a RESUME command or the end of the pause by itself resumes it.",
            pause + f" A pause that begins at tick b ends by itself at the start of tick b + {n}, before the "
            "completion step, unless a RESUME command ended it before: then the simulator writes `RESUMED <station>`, "
            "and the station is no longer paused. When several pauses end by themselves at one tick, they end in the "
            "order of the station letters. A pause ends by itself also at the tick at which the simulation ends, "
            "but it does not keep the simulation going: the end check does not wait for it, and a pause that has "
            "not ended when the simulation ends has no `RESUMED` event.",
            "A RESUME command names a station. When the station is not paused, also when the factory has no station "
            "of that letter, the simulator writes `RESUME_FAILED <station>`, with the letter that the command gives, "
            "and nothing else happens. Otherwise, the simulator writes `RESUMED <station>`, and the station is no "
            "longer paused from then on: from the dispatch step of the same tick on, the pause no longer keeps the "
            "station from starting jobs. A pause that a RESUME command ended does not end by itself later.",
            self.effects_text(spec, p),
        ]
        meetings = self.meetings_text(spec, p)
        if meetings:
            parts.append(meetings)
        return "\n\n".join(parts)

    def effects_text(self, spec, p):
        text = ("While a station is paused, it starts no job: in the dispatch step, no machine of the station counts as "
                "idle, so that no job starts on a machine of the station that holds no job"
                + (", and no job preempts a job on a machine of the station, whatever rule would allow it."
                   if spec.preempts() else "."))
        if p["mode"] == "GO":
            text += " The jobs on the machines of a paused station are processed in the run step as at any other station."
        else:
            text += (" In the run step of a tick in which a station is paused, the jobs on its machines are not "
                     "processed: their ticks left, their work time and the busy time of their machines stay as they "
                     "are.")
            goes_on = tuple(name for name in ("setups", "warmup") if spec.has(name))
            if goes_on:
                text += " " + GOES_ON[goes_on]
            text += (" Such a run step is one in which the machine holds its job but does not process it, so that the "
                     "work time of the job does not grow, for every rule of every section that reads whether a "
                     "machine processes its job or whether the work time of a job grows")
            sections = readers(spec)
            text += f", such as those of {and_list(sections)}." if sections else "."
        text += (" Everything else happens at a paused station as at any other station: jobs end their operations "
                 "in the completion step and leave its machines, jobs enter its queue, and the jobs in its queue "
                 "wait, so that their queue time grows.")
        return text

    def meetings_text(self, spec, p):
        sentences = []
        if spec.has("recall"):
            sentences.append("A machine of a paused station takes no job, also when its job was recalled (see Recall).")
        if spec.has("maintenance"):
            sentences.append("A pause does not stop maintenance: the machines of a paused station begin and end "
                             "maintenances as at any other station (see Maintenance).")
        if spec.has("energy"):
            sentences.append("A pause does not change which machines draw power (see Energy).")
        if spec.has("kanban"):
            sentences.append("For the kanban limit, a machine of a paused station that holds no job counts as a "
                             "machine that holds no job, as any other (see Kanban).")
        if spec.has("reserve"):
            sentences.append("For the reserve, in its rules and in the `RESERVE` line of the report, a machine of a "
                             "paused station does not count as idle (see Reserve).")
        return " ".join(sentences)

    def commands(self, spec, p):
        return ["`PAUSE at=<tick> station=<station>` pauses a station (see Pause).",
                "`RESUME at=<tick> station=<station>` resumes a paused station (see Pause)."]

    def workload_notes(self, spec, p):
        letters = and_list(list(STATION_LETTERS), "or")
        return [f"The station of a PAUSE or RESUME command is {letters}, and the factory need not have that station."]

    def events(self, spec, p):
        failed = ("A PAUSE command named no station of the factory, or a paused one." if p["repeat"] == "FAIL" else
                  "A PAUSE command named no station of the factory.")
        return [Event("PAUSED", "station", "The station was paused."),
                Event("RESUMED", "station", "The pause of the station ended."),
                Event("PAUSE_FAILED", "station", failed),
                Event("RESUME_FAILED", "station", "A RESUME command named no paused station.")]

    def step_notes(self, spec, p):
        preempt = ", and no job preempts a job on a machine of a paused station" if spec.preempts() else ""
        dispatch = [f"The machines of a paused station do not count as idle in this step{preempt} (see Pause)."]
        if spec.machine_pick == "IDLE":
            dispatch.append("For the machine that has been idle the longest, a `RESUMED` event counts, for each "
                            "machine of its station that holds no job at that moment, as if the last job of the "
                            "machine left it at the tick of that event (see Pause). When the rules of this step "
                            "give a machine several ticks at which its last job counts as having left it, the latest "
                            "of them counts.")
        notes = {"START": ["Before step 1, the pauses that end by themselves at tick t end (see Pause)."],
                 "DISPATCH": dispatch}
        if p["mode"] == "STOP":
            notes["RUN"] = ["The jobs on the machines of a paused station are not processed (see Pause)."]
        return notes

    def report_lines(self, spec, p):
        return ["A line per station, in the order of the station letters: `PAUSES <station> <pauses> <ticks>`, where "
                "pauses is the number of `PAUSED` events for the station and ticks is the number of run steps in "
                "which it was paused."]

    def extra_commands(self, gen, p, focus):
        """PAUSE commands, most for a station of the factory, most of them followed by a RESUME a few ticks later,
        some by a second PAUSE of the same station; and a few RESUME commands for a station that is not paused."""
        letters = gen.spec.station_names()
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            station = gen.rnd.choice(letters) if gen.chance(0.92) else gen.rnd.choice(STATION_LETTERS)
            at = gen.rnd.randint(0, 18)
            out.append((at, f"PAUSE at={at} station={station}"))
            if gen.chance(0.25 if focus else 0.1):
                again = at + gen.rnd.randint(0, p["ticks"])
                out.append((again, f"PAUSE at={again} station={station}"))
            if gen.chance(0.6):
                end = at + gen.rnd.randint(1, p["ticks"] + 3)
                out.append((end, f"RESUME at={end} station={station}"))
        if gen.chance(0.15 if focus else 0.05):
            at = gen.rnd.randint(0, 18)
            out.append((at, f"RESUME at={at} station={gen.rnd.choice(STATION_LETTERS)}"))
        return out
