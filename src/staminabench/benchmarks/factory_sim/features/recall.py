"""Recall (see engine/features/recall.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

PLACES = ("HEAD", "TAIL")
NUMBERS = (1, 2, 3)


def progress_text(spec) -> str:
    """What becomes of the progress of the operation of a job that leaves its machine as a preempted job does."""
    if spec.resume:
        return "It keeps the progress of its operation: when it starts again, it goes on with the ticks it had left."
    return "It loses the progress of its operation: it has all the ticks of the operation left again."


def cancel_causes(spec) -> list:
    """The reasons for which a job on a machine is cancelled when it leaves the machine, for the features in force."""
    cancel, maxflow = spec.params("cancel"), spec.params("maxflow")
    return (["its cancel is pending (see Cancelling)"] if cancel and cancel["mode"] == "AFTER" else []) + (
        ["it has expired (see Maximum flow time)"] if maxflow and maxflow["mode"] == "AFTER" else [])


class RecallDef(FeatureDef):
    NAME = "recall"
    TITLE = "Recall"
    ADDED = "Workload files can now take the job off a machine with the new command RECALL"

    def sample_params(self, spec, rnd):
        return {"to": rnd.choice(PLACES), "rest": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        new = "TAIL" if p["to"] == "HEAD" else "HEAD"
        rest = (ParamChange("rest", False, "A machine whose job was recalled can now take a job in the dispatch step "
                                           "of the same tick") if p["rest"] else
                ParamChange("rest", True, "A machine whose job was recalled now takes no job in the dispatch step of "
                                          "the same tick"))
        return [ParamChange("to", new, f"A recalled job now enters the queue at its {new.lower()}, instead of its "
                                       f"{p['to'].lower()}"), rest]

    def section(self, spec, p):
        keep = progress_text(spec)
        causes = cancel_causes(spec)
        ended = (f" When {and_list(causes, 'or')}, the job is cancelled right after its `RECALLED` event instead, and "
                 "it does not enter the queue." if causes else "")
        hold = spec.params("hold")
        held = (" A held job enters the state `HELD` instead of the queue (see Hold)."
                if hold and hold["busy"] == "FINISH" else "")
        preempt = (" So when no other machine of the station is idle, the first job of the queue of the station in "
                   "rule order can preempt a job on another machine of the station in that step (see Ticks)."
                   if spec.preempts() else "")
        not_preempt = " A recall is not a preemption: the simulator writes no `PREEMPT`." if spec.preempts() else ""
        rest = ("In the dispatch step of the tick of the recall, the machine does not count as idle, so that it takes "
                f"no job in that step: it can take one from the next tick on.{preempt}" if p["rest"] else
                "The machine can take a job in the dispatch step of the same tick, the recalled job too.")
        return ("A RECALL command recalls the job on a machine. When the factory has no machine of the name of the "
                "command, or that machine is idle, the simulator writes `RECALL_FAILED <machine>`, with the name of "
                "the command, and nothing else happens. Otherwise the simulator writes `RECALLED <job> <machine>` for "
                "the job on the machine, and the job leaves the machine before it ends its operation, so that the "
                f"machine is idle from then on. {keep} Then the job enters the queue of the station of the machine, "
                f"at its {p['to'].lower()}.{ended}{held}{not_preempt}\n\n{rest}")

    def commands(self, spec, p):
        return ["`RECALL at=<tick> machine=<machine>` takes the job off a machine (see Recall)."]

    def workload_notes(self, spec, p):
        return ["The machine of a RECALL command is the letter of a station followed by a number from 1 to 3, and "
                "the factory may have no machine of that name."]

    def events(self, spec, p):
        return [Event("RECALLED", "job, machine", "The job was recalled from the machine and left it."),
                Event("RECALL_FAILED", "machine", "A RECALL command named a machine that the factory does not have "
                                                  "or that is idle.")]

    def queue_entries(self, spec, p):
        return ["when it is recalled (see Recall)"]

    def head_entries(self, spec, p):
        return ["a recalled job"] if p["to"] == "HEAD" else []

    def step_notes(self, spec, p):
        if not p["rest"]:
            return {}
        return {"DISPATCH": ["A machine whose job was recalled at tick t does not count as idle in this step, so that "
                             "no job starts on it (see Recall)."]}

    def extra_commands(self, gen, p, focus):
        """RECALL commands, most of them for a machine of the station of an operation of a job, a few ticks after
        the job could reach it, and a few for a machine that the factory does not have."""
        commands = []
        counts = dict(zip(gen.spec.station_names(), gen.spec.stations))
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            tick, _, _, route = gen.rnd.choice(gen.releases)
            ops = [token for token in route if gen.is_operation(token)]
            k = gen.rnd.randrange(len(ops))
            station = ops[k][0] if gen.chance(0.8) else gen.rnd.choice(gen.spec.station_names())
            number = gen.rnd.randint(1, counts[station]) if gen.chance(0.85) else gen.rnd.choice(NUMBERS)
            at = tick + gen.rnd.randint(1, 4 + 3 * k)
            commands.append((at, f"RECALL at={at} machine={station}{number}"))
        return commands
