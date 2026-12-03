"""Expediting (see engine/features/expedite.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

ALLOWS = ("ANY", "RAISE")


class ExpediteDef(FeatureDef):
    NAME = "expedite"
    TITLE = "Expedite"
    ADDED = "Workload files can now set the priority of a job with the new command EXPEDITE"

    def sample_params(self, spec, rnd):
        return {"head": rnd.random() < 0.5, "allow": rnd.choice(ALLOWS)}

    def param_changes(self, spec, p, rnd):
        head = (ParamChange("head", False, "A queued job that an EXPEDITE command names now keeps its place in its "
                                           "queue, instead of moving to its head") if p["head"] else
                ParamChange("head", True, "A queued job that an EXPEDITE command names now also moves to the head of "
                                          "its queue"))
        allow = (ParamChange("allow", "RAISE", "An EXPEDITE command now fails when its priority is not more urgent "
                                               "than the effective priority of the job") if p["allow"] == "ANY" else
                 ParamChange("allow", "ANY", "An EXPEDITE command now sets the priority of the job also when its "
                                             "priority is not more urgent than the effective priority of the job"))
        return [head, allow]

    def section(self, spec, p):
        raise_only = (", or the priority of the command is not more urgent than the effective priority of the job at "
                      "that moment (see Jobs)" if p["allow"] == "RAISE" else "")
        any_prio = ("" if p["allow"] == "RAISE" else
                    " The priority of the command can be more urgent, less urgent or as urgent as before.")
        preempt = (" So a queued job that becomes more urgent than a job on a machine of its station can preempt it "
                   "in the dispatch step of the same tick, and a job on a machine that becomes less urgent can be "
                   "preempted then (see Dispatching rule)." if spec.rule == "PRIORITY" and spec.preempt else "")
        if p["head"]:
            hold = spec.params("hold")
            held = (" A held job in a queue moves to its head too, and the rule order still leaves it out (see Hold)."
                    if hold and hold["queued"] == "STAY" else "")
            place = ("When the job is queued, it also moves to the head of its queue, before every other job of the "
                     "queue: it does not leave the queue, and the simulator writes no `QUEUE`." + held)
        else:
            place = "A queued job keeps its place in its queue."
        return ("An EXPEDITE command sets the priority of a job to the priority of the command, the value of its key "
                "`prio`. When no job of that name has been created, or the job has terminated" + raise_only + ", the "
                "simulator writes `EXPEDITE_FAILED <job>`, and nothing else happens. Otherwise the priority of the "
                "job becomes the priority of the command, and the simulator writes `EXPEDITED <job> <priority>`, with "
                f"that priority.{any_prio} The command sets the priority of the job, from which its effective "
                "priority starts (see Jobs), in every state of the job. The new priority counts at once, for every "
                f"rule that reads the priority or the urgency of the job from then on.{preempt} {place}")

    def commands(self, spec, p):
        return ["`EXPEDITE at=<tick> name=<job> prio=<priority>` sets the priority of a job (see Expedite)."]

    def workload_notes(self, spec, p):
        return ["The name of an EXPEDITE command can be a name that no RELEASE command has, and its `prio` is a "
                "priority."]

    def events(self, spec, p):
        return [Event("EXPEDITED", "job, priority", "The priority of the job was set to the priority."),
                Event("EXPEDITE_FAILED", "job", "An EXPEDITE command could not set the priority of the job.")]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 4) if focus else (1 if gen.chance(0.5) else 0)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            if gen.chance(0.1):
                name = gen.new_name()
            # Often at or right after its release, when the job is likely queued with others.
            at = max(0, tick + (gen.rnd.randint(0, 2) if gen.chance(0.5) else gen.rnd.randint(-1, 12)))
            commands.append((at, f"EXPEDITE at={at} name={name} prio={gen.rnd.randint(1, 9)}"))
        return commands
