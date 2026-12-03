"""Trace (see engine/features/trace.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.histogram import blocked_text, stop_causes, stops_text
from staminabench.benchmarks.factory_sim.texts import and_list

UNTILS = ("END", "FINISH")
MODES = ("PROCESSED", "HELD")


def until_summary(until: str) -> str:
    return {"END": "until it terminates", "FINISH": "only until its next `FINISH` event"}[until]


def followers(spec):
    """The jobs that the simulator creates from a job and that can take over its trace, for the features on."""
    return ([] if not spec.has("split") else ["children"]) + ([] if not spec.has("replace") else ["replacement"])


class TraceDef(FeatureDef):
    NAME = "trace"
    TITLE = "Trace"
    ADDED = ("Jobs can now be traced with the new command TRACE, which writes an event about the traced job in the "
             "run steps in which it is on a machine")

    def sample_params(self, spec, rnd):
        return {"until": rnd.choice(UNTILS), "follow": rnd.random() < 0.5, "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        until = "FINISH" if p["until"] == "END" else "END"
        changes = [ParamChange("until", until, f"A TRACE command now traces a job {until_summary(until)}, instead of "
                                               f"{until_summary(p['until'])}")]
        if stop_causes(spec):
            changes.append(
                ParamChange("mode", "HELD", "A traced job now has a `TRACE` line also for the run steps in which it is "
                                            "on a machine that does not process it")
                if p["mode"] == "PROCESSED" else
                ParamChange("mode", "PROCESSED", "A traced job now has a `TRACE` line only for the run steps in which "
                                                 "a machine processes it"))
        jobs = followers(spec)
        if jobs:
            what = and_list([{"children": "the children", "replacement": "the replacement"}[j] for j in jobs])
            verb, their = ("is", "its") if jobs == ["replacement"] else ("are", "their")
            state = "no longer" if p["follow"] else "now"
            changes.append(ParamChange("follow", not p["follow"], f"{what[0].upper()}{what[1:]} of a traced job {verb} "
                                                                  f"{state} traced from {their} creation"))
        return changes

    def section(self, spec, p):
        end = "until it terminates" if p["until"] == "END" else "until its next `FINISH` event or until it terminates"
        command = ("A TRACE command traces a job. When no job of that name has been created, or the job has "
                   "terminated, or it is already traced, the simulator writes `TRACE_FAILED <job>`, and nothing else "
                   "happens. Otherwise the simulator writes `TRACED <job> <state>`, with the state of the job at that "
                   "moment as the Jobs section names it, such as `QUEUED` or `WAITING`, and the job is traced from "
                   "then on, "
                   f"{end}.")
        if p["until"] == "FINISH":
            command += (" When a traced job ends an operation, it is no longer traced from its `FINISH` event on, so "
                        "that a later TRACE command can trace it again. A job that leaves its machine without a "
                        "`FINISH` event stays traced.")
            if spec.has("outsourcing"):
                command += (" An outsourced operation ends without a `FINISH` event (see Outsourcing), so that its end "
                            "does not end the trace.")
        if p["mode"] == "PROCESSED":
            which = ("every traced job that a machine processed in that run step, so that its work time grew by 1 "
                     "(see Ticks)")
            stops = stops_text(spec)
            extra = f" {stops} Such a run step writes no `TRACE` line for the job." if stops else ""
        else:
            causes = stop_causes(spec)
            such = f", such as {and_list(causes, 'or')}" if causes else ""
            which = ("every traced job that is on a machine during that run step, whether the machine processed it "
                     f"in it or not{such}")
            extra = (" In a run step in which the machine does not process the job, its ticks left stay as they are."
                     if causes else "")
        if spec.has("speeds"):
            extra += (" On a fast machine, left is what is left after the machine took all its ticks off in the run "
                      "step (see Speeds).")
        blocked = blocked_text(spec, "a blocked job writes no `TRACE` line")
        if blocked:
            extra += f" {blocked}"
        lines = (f"At the end of the run step of every tick, the simulator writes `TRACE <job> <machine> <left>` for "
                 f"{which}, with the machine and with left, the ticks left of the operation of the job at the end of "
                 "the run step. These lines come one after another in the machine order of their machines. "
                 f"{extra.strip()}").strip()
        if spec.has("wiplog") and spec.param("wiplog", "point") == "RUN":
            lines += (" When the WIP log counts the jobs at the end of the same run step (see WIP log), its `WIP` "
                      "line comes before these lines.")
        rules = [command, lines]
        follow = []
        if spec.has("split"):
            follow.append("A child that an S step of a traced job creates (see Splitting) is traced from its creation, "
                          "as if a TRACE command had traced it then, without a `TRACED` event." if p["follow"] else
                          "A child that an S step creates is not traced, whatever its job.")
        if spec.has("replace"):
            follow.append("The replacement of a job that is traced when it terminates (see Replacement) is traced from "
                          "its creation, as if a TRACE command had traced it then, without a `TRACED` event."
                          if p["follow"] else "A replacement is not traced, whatever the job it replaces.")
        if spec.has("join"):
            follow.append("When a split joins (see Joining), the lot that goes on is traced only when it was traced "
                          "before: the lots that merge into it do not pass their traces to it.")
        if follow:
            rules.append(" ".join(follow))
        return "\n\n".join(rules)

    def commands(self, spec, p):
        return ["`TRACE at=<tick> name=<job>` traces a job (see Trace)."]

    def workload_notes(self, spec, p):
        return ["The name of a TRACE command can be a name that no RELEASE command has."]

    def events(self, spec, p):
        meaning = ("A machine processed the traced job in the run step, which has these ticks left."
                   if p["mode"] == "PROCESSED" else
                   "The traced job was on the machine in the run step, and has these ticks left.")
        return [Event("TRACED", "job, state", "A TRACE command began to trace the job, which is in the state."),
                Event("TRACE_FAILED", "job", "A TRACE command could not trace the job."),
                Event("TRACE", "job, machine, left", meaning)]

    def step_notes(self, spec, p):
        return {"RUN": ["At the end of this step, the traced jobs write their `TRACE` lines (see Trace)."]}

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            roll = gen.rnd.random()
            if roll < 0.08:
                name = gen.new_name()
            elif roll < 0.2 and gen.spec.has("split"):
                name = f"{name}.1"
            elif roll < 0.3 and gen.spec.has("replace"):
                name = f"{name}r"
            at = tick + gen.rnd.randint(0, 12)
            commands.append((at, f"TRACE at={at} name={name}"))
            if p["until"] == "FINISH" and gen.chance(0.4):
                again = at + gen.rnd.randint(1, 10)
                commands.append((again, f"TRACE at={again} name={name}"))
        return commands
