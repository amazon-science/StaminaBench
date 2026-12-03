"""Status (see engine/features/status.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.snapshot import moment_text
from staminabench.benchmarks.factory_sim.texts import and_list

WHENS = ("NOW", "END")  # the line is written when the command takes effect, or at the end of the run step

WHEN_SUMMARIES = {"NOW": "when the command takes effect", "END": "at the end of the run step of its tick"}


class StatusDef(FeatureDef):
    NAME = "status"
    TITLE = "Status"
    ADDED = "The new command STATUS writes the status of a job"

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(WHENS)}

    def param_changes(self, spec, p, rnd):
        new = "END" if p["when"] == "NOW" else "NOW"
        return [ParamChange("when", new, f"A STATUS command now writes its line {WHEN_SUMMARIES[new]}, instead of "
                                         f"{WHEN_SUMMARIES[p['when']]}")]

    def section(self, spec, p):
        if p["when"] == "NOW":
            when = ("The simulator writes the line of a STATUS command when the command takes effect, in the "
                    "commands step, at its place in file order (see Ticks), with the job as it is at that moment: "
                    f"{moment_text(spec)}.")
        else:
            others = ((["the `WIP` line of the WIP log (see WIP log)"]
                       if spec.has("wiplog") and spec.param("wiplog", "point") == "RUN" else [])
                      + (["the `TRACE` lines (see Trace)"] if spec.has("trace") else []))
            before = (f" They come before {and_list(others)} that the simulator writes at the end of the same run step."
                      if others else "")
            when = ("A STATUS command takes effect in the commands step (see Ticks), but the simulator writes its "
                    "line at the end of the run step of that tick, with the job as it is then, after the dispatch "
                    "step and the run step of the tick. The lines of the STATUS commands of one tick come in the file "
                    f"order of their commands.{before} The name of a command is looked up when its line is written, so "
                    "that a job that a later command of the same tick created has been created by then.")
        head = (f"A STATUS command writes the status of a job, and changes nothing. {when} When no job of the name "
                "of the command has been created by then, the simulator writes `STATUS_FAILED <job>`, with the name "
                "of the command. Otherwise it writes `STATUS <job> <state> <place> <left> <priority> <work> "
                "<queue>`, with these fields:")
        place = ("place is the station whose queue holds the job when it is `QUEUED`, the machine that it is on when it "
                 "is `BUSY`, and the reason of its last `WAIT` event (see Output) when it is `WAITING`.")
        reasons = []
        if spec.has("racks") and spec.param("racks", "full") == "WAIT":
            reasons.append("a job that waits for a slot of the curing rack has the reason `RACK`, and `CURE` once "
                           "it took a slot (see Curing racks)")
        if spec.has("transport"):
            reasons.append("a job that waits for a vehicle has the reason `VEHICLE`, and `MOVE` once it took one "
                           "(see Transport)")
        if reasons:
            place += " So " + "; and ".join(reasons) + "."
        if spec.has("reroute") and spec.transfer:
            place += (" A job whose wait for a move was turned by a REROUTE command into a wait that is not for a "
                      "move (see Rerouting) keeps the reason `MOVE`.")
        if spec.has("buffers"):
            place += " When the job is `BLOCKED`, place is the station it is blocked for (see Buffers)."
        place += " In any other state, place is `-`."
        fields = [
            "state is the state of the job (see Jobs).",
            place,
            "left is the ticks left of the operation of the job (see Routes) when it is `QUEUED` or `BUSY`, and `-` "
            "in any other state.",
            "priority is the effective priority of the job at that moment (see Jobs), or `-` when the job has "
            "terminated.",
            "work and queue are the work time and the queue time of the job so far (see Report): the numbers of run "
            "steps until then in which a machine processed it and in which it waited in a queue. "
            + ("The run step of the tick of the command has not happened yet." if p["when"] == "NOW" else
               "The run step of the tick of the command counts."),
        ]
        parts = [head + "\n\n" + "\n".join(f"- {f}" for f in fields)]
        idle = [c for c, on in (("while the machine is set up for it (see Setups)", spec.has("setups")),
                                ("while the machine is down (see Breakdowns)",
                                 spec.has("breakdowns") and spec.param("breakdowns", "mode") == "STAY"),
                                ("in a break tick (see Shifts)",
                                 spec.has("shifts") and spec.param("shifts", "mode") == "STOP"),
                                ("while the machine warms up (see Warmup)", spec.has("warmup"))) if on]
        if idle:
            parts.append("A job is `BUSY` from its `START` event until it leaves its machine, with that machine as "
                         "its place, also in the run steps in which the machine does not process it, such as "
                         + and_list(idle, "or") + ".")
        if spec.has("hold"):
            parts.append("A held job that is not in the state `HELD`, such as a held job that keeps waiting, has the "
                         "status of the state it is in (see Hold).")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`STATUS at=<tick> name=<job>` writes the status of a job (see Status)."]

    def workload_notes(self, spec, p):
        return ["The name of a STATUS command can be a name that no RELEASE command has."]

    def events(self, spec, p):
        return [Event("STATUS", "job, state, place, left, priority, work, queue",
                      "The status of the job (see Status)."),
                Event("STATUS_FAILED", "job", "A STATUS command named no job that has been created.")]

    def step_notes(self, spec, p):
        if p["when"] == "NOW":
            return {}
        return {"RUN": ["At the end of this step, the simulator writes the lines of the STATUS commands of tick t "
                        "(see Status)."]}

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(3, 6) if focus else (gen.rnd.randint(1, 2) if gen.chance(0.4) else 0)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            if gen.chance(0.08):
                name = gen.new_name()
            elif gen.spec.has("split") and gen.chance(0.25):
                name += ".1"
            elif gen.spec.has("replace") and gen.chance(0.2):
                name += "r"
            at = max(0, tick + gen.rnd.randint(-2, 20))
            commands.append((at, f"STATUS at={at} name={name}"))
        return commands
