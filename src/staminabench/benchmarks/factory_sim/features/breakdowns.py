"""Breakdowns (see engine/features/breakdowns.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("HEAD", "TAIL", "STAY")  # what the job on a machine that breaks down does
MAX_NUMBER = 3  # the machine numbers that DOWN and UP commands name

MODE_SUMMARIES = {
    "HEAD": "leaves it and enters the queue of its station at its head",
    "TAIL": "leaves it and enters the queue of its station at its tail",
    "STAY": "stays on it without being processed until the machine is up again",
}
MODE_INSTEAD = {
    "HEAD": "leaving it for the head of the queue of its station",
    "TAIL": "leaving it for the tail of the queue of its station",
    "STAY": "staying on it until the machine is up again",
}


class BreakdownsDef(FeatureDef):
    NAME = "breakdowns"
    TITLE = "Breakdowns"
    ADDED = "Machines can now break down and be repaired, with the new commands DOWN and UP"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("mode", new, f"The job on a machine that breaks down now {MODE_SUMMARIES[new]}, instead "
                                         f"of {MODE_INSTEAD[p['mode']]}")
                for new in MODES if new != p["mode"]]

    def section(self, spec, p):
        return "\n\n".join([
            "Every machine is up or down, and at tick 0 every machine is up. A DOWN command breaks a machine down, "
            "and an UP command repairs it. A machine that is down takes no job: in the dispatch step it does not "
            "count as idle, so that no job starts on it.",
            "A DOWN command names a machine. When the factory has no machine of that name, or the machine is down, "
            "the simulator writes `DOWN_FAILED <machine>`, with the name that the command gives, and nothing else "
            "happens. Otherwise, the simulator writes `DOWN <machine>`, and the machine is down from then on. "
            + self.held_text(spec, p),
            "An UP command names a machine. When the factory has no machine of that name, or the machine is up, the "
            "simulator writes `UP_FAILED <machine>`, with the name that the command gives, and nothing else happens. "
            "Otherwise, the simulator writes `UP <machine>`, and the machine is up from then on: from the dispatch "
            "step of the same tick on, the breakdown no longer keeps it from taking a job"
            + (", and from the run step of that tick on, it no longer keeps the job on it, if any, from being "
               "processed." if p["mode"] == "STAY" else "."),
        ])

    def held_text(self, spec, p):
        """What happens to the job on a machine that breaks down."""
        if p["mode"] == "STAY":
            text = ("When the machine holds a job, the job stays on the machine and stays `BUSY`, but it is not "
                    "processed while the machine is down: in every run step in which the machine is down, the ticks "
                    "left of its operation, its work time and the busy time of the machine stay as they are.")
            if spec.has("setups"):
                text += (" A breakdown does not stop a setup: in a run step in which the machine is down and its "
                         "setup is not done, the machine is set up as the Setups section says, and the job is not "
                         "processed.")
            return text
        place = "head" if p["mode"] == "HEAD" else "tail"
        whatever = ", whatever the rules for a preempted job" if spec.preempts() else ""
        text = ("When the machine holds a job, the job leaves the machine right after the `DOWN` event, without an "
                f"event of its own, and enters the queue of its station at its {place}. It keeps the progress of its "
                f"operation{whatever}: when it starts again, it goes on with the ticks it had left.")
        if spec.has("lastmachine"):
            text += " The machine that broke down stays its last machine at the station (see Last machine)"
            text += (", so that the job can start again only on that machine, and not before the machine is up again."
                     if spec.param("lastmachine", "wait") else ".")
        if spec.has("cancel") and spec.param("cancel", "mode") == "AFTER":
            text += (" When the cancel of that job is pending (see Cancelling), `DOWN` is the event with which it "
                     "leaves the machine: it is cancelled right after that event, instead of entering the queue.")
        return text

    def commands(self, spec, p):
        return ["`DOWN at=<tick> machine=<machine>` breaks a machine down (see Breakdowns).",
                "`UP at=<tick> machine=<machine>` repairs a machine (see Breakdowns)."]

    def workload_notes(self, spec, p):
        return [f"The machine of a DOWN or UP command is the letter of a station of the factory followed by a number "
                f"from 1 to {MAX_NUMBER}, such as `A{MAX_NUMBER}`, and the factory need not have that machine."]

    def events(self, spec, p):
        return [Event("DOWN", "machine", "The machine broke down."),
                Event("UP", "machine", "The machine was repaired."),
                Event("DOWN_FAILED", "machine", "A DOWN command named no machine that is up."),
                Event("UP_FAILED", "machine", "An UP command named no machine that is down.")]

    def queue_entries(self, spec, p):
        return [] if p["mode"] == "STAY" else ["when its machine breaks down"]

    def head_entries(self, spec, p):
        return ["a job whose machine broke down"] if p["mode"] == "HEAD" else []

    def order_rules(self, spec, p):
        if p["mode"] != "STAY" or not spec.preempts():
            return []
        return ["A job on a machine that is down (see Breakdowns) cannot be preempted: when a rule picks the job to "
                "preempt, it leaves out the jobs on machines that are down."]

    def step_notes(self, spec, p):
        dispatch = ["A machine that is down does not count as idle in this step, so that no job starts on it (see "
                    "Breakdowns)."]
        if spec.machine_pick == "IDLE":
            dispatch.append("For the machine that has been idle the longest, an `UP` event on a machine that holds "
                            "no job counts as if its last job left it at the tick of that event (see Breakdowns).")
        notes = {"DISPATCH": dispatch}
        if p["mode"] == "STAY":
            notes["RUN"] = ["A job on a machine that is down is not processed (see Breakdowns)."]
        return notes

    def report_lines(self, spec, p):
        setup = (", also those in which it was set up for its job (see Setups)"
                 if p["mode"] == "STAY" and spec.has("setups") else "")
        return ["A line per machine, in machine order: `DOWNTIME <machine> <downs> <ticks>`, where downs is the "
                f"number of `DOWN` events on the machine and ticks is the number of run steps in which it was "
                f"down{setup}."]

    def extra_commands(self, gen, p, focus):
        letters = gen.spec.station_names()
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            k = gen.rnd.randrange(len(letters))
            top = gen.spec.stations[k] if gen.chance(0.9) else MAX_NUMBER
            machine = f"{letters[k]}{gen.rnd.randint(1, top)}"
            at = gen.rnd.randint(0, 18)
            out.append((at, f"DOWN at={at} machine={machine}"))
            if gen.chance(0.92):
                up = at + gen.rnd.randint(1, 8)
                out.append((up, f"UP at={up} machine={machine}"))
        if gen.chance(0.15 if focus else 0.05):  # an UP for a machine that is up
            k = gen.rnd.randrange(len(letters))
            at = gen.rnd.randint(0, 18)
            out.append((at, f"UP at={at} machine={letters[k]}{gen.rnd.randint(1, MAX_NUMBER)}"))
        return out
