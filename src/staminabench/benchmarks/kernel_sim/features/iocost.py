"""I/O cost (see engine/features/iocost.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

EXTRAS = (1, 2, 3, 4)
WHERES = ("ANY", "OTHER")


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def where_text(where: str) -> str:
    return ("at its first dispatch after the I instruction" if where == "ANY" else
            "at its first dispatch after the I instruction when that dispatch is on another CPU")


class IocostDef(FeatureDef):
    NAME = "iocost"
    TITLE = "I/O cost"
    ADDED = "After an I instruction, a process now reloads: the C instruction after it gets extra ticks"

    def sample_params(self, spec, rnd):
        return {"extra": rnd.choice(EXTRAS[:3]), "where": rnd.choice(WHERES) if spec.cpus > 1 else "ANY"}

    def param_changes(self, spec, p, rnd):
        extra = rnd.choice([e for e in EXTRAS if abs(e - p["extra"]) == 1])
        changes = [ParamChange("extra", extra, f"A reload after an I instruction now adds {ticks_text(extra)} to the "
                                               f"C instruction after it instead of {ticks_text(p['extra'])}")]
        if spec.cpus > 1:
            where = "OTHER" if p["where"] == "ANY" else "ANY"
            changes.append(ParamChange("where", where, f"A process now reloads {where_text(where)}, instead of "
                                                       f"{where_text(p['where'])}"))
        return changes

    def section(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import and_list
        extra = ticks_text(p["extra"])
        after = ["the `DISPATCH` event"] + (["the `SWITCH` event"] if spec.has("switchcost") else []) + (
            ["the `CPU_WAKE` event"] if spec.has("idle") else [])
        events = ("the `DISPATCH` event" if len(after) == 1 else
                  "the events of the dispatch: the `DISPATCH` event, and " + and_list(after[1:]) + ", if any")
        if p["where"] == "ANY":
            rule = (f"At its first dispatch after an I instruction, a process reloads: its current C instruction, "
                    f"the one after the I instruction, gets {extra} more.")
        else:
            rule = ("At its first dispatch after an I instruction, a process reloads when it is dispatched on "
                    "another CPU than the one on which it took the I instruction: its current C instruction, the one "
                    f"after the I instruction, gets {extra} more. When that first dispatch is on the CPU on which it "
                    "took the I instruction, it does not reload.")
        parts = [
            f"{rule} When a process reloads, the simulator writes `RELOAD <process> {p['extra']}` right after "
            f"{events}. Only "
            "the first dispatch after the I instruction counts: a process that leaves its CPU before it ends the C "
            "instruction does not reload again at a later dispatch, on whatever CPU. A process that terminates "
            "before that first dispatch never reloads.",
            "The ticks that a reload adds are ticks of the C instruction like the others: the process runs them in "
            "the run steps in which it runs, and it ends the instruction when it has run all of them. They are "
            "added at the dispatch, so that a process that has not been dispatched since its I instruction has only "
            "the ticks of the C instruction itself left, whatever happened to it in between.",
        ]
        cases = (["a request to a device (see Devices)"] if spec.has("devices") else []) + (
            ["one whose device queue was full (see Device queues)"] if spec.has("ioqueue") else [])
        parts[-1] += (" Every I instruction counts, whatever the length of the wait"
                      + (", also " + and_list(cases) if cases else "") + ".")
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("RELOAD", "process, ticks", "The C instruction of the process got that many more ticks at its "
                                                  "first dispatch after an I instruction.")]

    def shape_program(self, gen, p, prog, focus):
        if focus and gen.chance(0.7):
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), gen.io())
        return prog


def reload_text(spec) -> str:
    """The sentence on reloads for the texts of the policies that read the ticks left, with a leading space."""
    return " A reload adds its ticks to the ticks left at the dispatch (see I/O cost)." if spec.has("iocost") else ""
