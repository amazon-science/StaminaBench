"""Cancelling (see engine/features/cancel.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("NOW", "AFTER")


class CancelDef(FeatureDef):
    NAME = "cancel"
    TITLE = "Cancelling"
    ADDED = "Jobs can now be cancelled with the new command CANCEL"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "NOW":
            return [ParamChange("mode", "AFTER", "A job on a machine is now cancelled only when it leaves the machine, "
                                                 "instead of at once")]
        return [ParamChange("mode", "NOW", "A job on a machine is now cancelled at once, instead of when it leaves the "
                                           "machine")]

    def section(self, spec, p):
        failed = ("When no job of that name has been created, or the job has terminated, the simulator writes "
                  "`CANCEL_FAILED <job>`, and nothing else happens." if p["mode"] == "NOW" else
                  "When no job of that name has been created, or the job has terminated, or its cancel is pending "
                  "(see below), the simulator writes `CANCEL_FAILED <job>`, and nothing else happens.")
        at_once = ("Otherwise the job is cancelled at once: the simulator writes `CANCELLED <job>`, and the job "
                   "terminates in the state `CANCELLED`. A queued job leaves its queue, a job on a machine leaves "
                   "the machine, and the wait of a waiting job ends without a wakeup.")
        if p["mode"] == "NOW":
            return f"A CANCEL command cancels a job. {failed} {at_once}"
        leaves = "`FINISH` or `PREEMPT`" if spec.preempts() else "`FINISH`"
        return (f"A CANCEL command cancels a job. {failed} A job on a machine is not cancelled at once: the "
                "simulator writes `CANCEL_PENDING <job>`, and its cancel is pending until the job leaves the machine, "
                f"for any reason. Right after the event with which it leaves the machine, such as {leaves}, the "
                "simulator writes `CANCELLED <job>`, and the job terminates in the state `CANCELLED`, "
                "instead of going on with its route or entering a queue. This holds also when the job leaves the "
                "machine because it ends the last operation of its route: the simulator writes `CANCELLED` instead "
                "of `DONE`, and the job does not finish its route. A job in any other state is cancelled at "
                "once: the simulator writes `CANCELLED <job>`, and the job terminates in the state `CANCELLED`. A "
                "queued job leaves its queue, and the wait of a waiting job ends without a wakeup.")

    def commands(self, spec, p):
        return ["`CANCEL at=<tick> name=<job>` cancels a job (see Cancelling)."]

    def workload_notes(self, spec, p):
        return ["The name of a CANCEL command can be a name that no RELEASE command has."]

    def finish_exceptions(self, spec, p):
        return ["a job whose cancel is pending (see Cancelling)"] if p["mode"] == "AFTER" else []

    def events(self, spec, p):
        events = [Event("CANCELLED", "job", "The job was cancelled."),
                  Event("CANCEL_FAILED", "job", "A CANCEL command could not cancel the job.")]
        if p["mode"] == "AFTER":
            events.insert(1, Event("CANCEL_PENDING", "job", "The job will be cancelled when it leaves its machine."))
        return events

    def states(self, spec, p):
        return [("CANCELLED", "it was cancelled")]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            if gen.chance(0.1):
                name = gen.new_name()
            commands.append((tick + gen.rnd.randint(0, 15), f"CANCEL at={{}} name={name}"))
        return [(t, line.format(t)) for t, line in commands]
