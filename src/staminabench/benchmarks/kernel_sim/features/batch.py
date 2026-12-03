"""Batch processes (see engine/features/batch.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.idle import restricted

VICTIMS = ("CPU", "URGENCY")


def victim_text(victim: str) -> str:
    if victim == "CPU":
        return "the one on the highest-numbered CPU"
    return "the least urgent one, and among equally urgent ones the one on the highest-numbered CPU"


class BatchDef(FeatureDef):
    NAME = "batch"
    TITLE = "Batch processes"
    ADDED = ("SPAWN commands can now create batch processes, which run after all other processes and give way to "
             "them")

    def sample_params(self, spec, rnd):
        return {"victim": rnd.choice(VICTIMS)}

    def param_changes(self, spec, p, rnd):
        new = "URGENCY" if p["victim"] == "CPU" else "CPU"
        return [ParamChange("victim", new, f"A process that preempts a batch process now preempts, among the running "
                                           f"batch processes, {victim_text(new)}, instead of "
                                           f"{victim_text(p['victim']).split(',')[0]}")]

    def section(self, spec, p):
        child = (" A child that an F instruction creates from a batch process is a batch process too." if
                 spec.has("fork") else "")
        return ("A SPAWN command with the key `batch=1` creates a batch process." + child + " Every other process "
                "is not a batch process. A process is a batch process, or not one, for its whole life. The rules "
                "for batch processes in the policy order and in preemption are in the Scheduling policy section.")

    def spawn_keys(self, spec, p):
        return [("batch=1", "The key `batch` always has the value 1.")]

    def order_rules(self, spec, p):
        edf = spec.has("edf")
        last = (" This holds for real-time processes too: a batch process that is a real-time process comes after "
                "every process that is not a batch process." if edf else "")
        rt = ", also when it is a real-time process" if edf else ""
        first = "neither a batch process nor a real-time process" if edf else "not a batch process"
        running = "a batch process that is not a real-time process" if edf else "a batch process"
        cpus = " on a CPU on which the first process can run" if restricted(spec) else ""
        return [
            "Batch processes (see Batch processes) come after all other processes in policy order." + last +
            " Batch processes, and the other processes, keep among themselves the order that the rules above give "
            "them.",
            "A batch process never preempts: when the first process in policy order is a batch process, no running "
            f"process is preempted, by any rule{rt}.",
            "The other processes preempt batch processes under every policy. In the dispatch step, when no process "
            f"of the ready queue can be dispatched, the first process in policy order is {first}, and {running} "
            f"runs{cpus}, the first process preempts one of these running batch processes (see Ticks): "
            f"{victim_text(p['victim'])}. The rule of the policy above does not apply then.",
        ]

    def adds_preemption(self, spec, p):
        return True

    def spawn_fields(self, gen, p, name, focus):
        return ["batch=1"] if gen.chance(0.45 if focus else 0.15) else []
