"""Top processes (see engine/features/top.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

SCOPES = ("LIVE", "ALL")
ORDERS = ("CPU", "SHARE")


def order_text(order: str) -> str:
    return "the most CPU time" if order == "CPU" else "the largest share"


class TopDef(FeatureDef):
    NAME = "top"
    TITLE = "Top processes"
    ADDED = "Workload files can now list the processes that ran the most with the new command TOP"

    def sample_params(self, spec, rnd):
        return {"scope": rnd.choice(SCOPES), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        order = "SHARE" if p["order"] == "CPU" else "CPU"
        scope = ParamChange("scope", "ALL", "A TOP command now also lists the processes that have terminated") if (
            p["scope"] == "LIVE") else ParamChange("scope", "LIVE", "A TOP command now lists only the processes that "
                                                                    "have not terminated")
        return [scope, ParamChange("order", order, f"The lines of a TOP command now start with the processes with "
                                                   f"{order_text(order)}, instead of those with "
                                                   f"{order_text(p['order'])}")]

    def section(self, spec, p):
        if p["scope"] == "LIVE":
            who = "the processes that have not terminated"
            end = "t is the tick of the command"
        else:
            who = "all the processes that have been created, those that have terminated included"
            end = ("t is the tick of the command for a process that has not terminated, and the finish tick of the "
                   "process for a process that has terminated")
        aging = " This lifetime is not the age of the Aging section." if spec.has("aging") else ""
        key = "CPU time" if p["order"] == "CPU" else "share"
        least = "the least CPU time" if p["order"] == "CPU" else "the smallest share"
        return (f"A TOP command takes effect in the commands step, after the commands before it in the file. It looks "
                f"at {who}. It puts them in order, from the process with {order_text(p['order'])} to the one with "
                f"{least}, and processes of equal {key} in the order in which they were created. Then it writes at "
                "once a line `TOP <process> <cpu> <share>` for each of the first k processes of this order, in this "
                "order, where k is the value of its key `n`. When it looks at fewer than k processes, it writes a "
                "line for each of them, and when it looks at none, it writes the single line `TOP -`.\n\n"
                f"The field cpu is the CPU time of the process at that moment, the number of ticks it has run so far. "
                f"The lifetime of a process is t − b, where b is its creation tick, the tick at which it was created, "
                f"and {end}. The field share is ⌊100 × c / l⌋, where c is the CPU time and l the lifetime of the "
                f"process, or 0 when the lifetime is 0.{aging}")

    def commands(self, spec, p):
        return ["`TOP at=<tick> n=<k>` lists the processes that ran the most (see Top processes)."]

    def workload_notes(self, spec, p):
        return ["In a TOP command, k is a number from 1 to 4."]

    def events(self, spec, p):
        return [Event("TOP", "process, CPU time, share", "A line of a TOP command, or `-` (see Top processes).")]

    def extra_commands(self, gen, p, focus):
        last = max(tick for tick, _, _, _ in gen.spawns) + 15
        out = []
        for _ in range(gen.rnd.randint(2, 4) if focus else gen.rnd.randint(0, 1)):
            at = gen.rnd.randint(1, last)
            out.append((at, f"TOP at={at} n={gen.rnd.randint(1, 4)}"))
        return out
