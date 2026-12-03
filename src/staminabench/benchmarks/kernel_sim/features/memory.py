"""Memory (see engine/features/memory.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

SIZES = (12, 16, 20)
FITS = ("FIRST", "BEST", "WORST")
ORDERS = ("STRICT", "FIT")
PRESSING = ("compaction", "swap", "oom")  # features whose focus is also a focus on memory


def fit_text(p) -> str:
    if p["fit"] == "FIRST":
        return "the hole with the smallest address among the holes that are large enough for it"
    if p["fit"] == "BEST":
        return ("the smallest of the holes that are large enough for it, and among equally small ones the one with "
                "the smallest address")
    return ("the largest of the holes that are large enough for it, and among equally large ones the one with the "
            "smallest address")


def room(spec):
    """With compaction or swapping on: how a process can get a block without a large enough hole, and where that is
    defined; else None."""
    ways = [(name, title) for feature, name, title in (("compaction", "compaction", "Compaction"),
                                                          ("swap", "swapping", "Swapping")) if spec.has(feature)]
    if not ways:
        return None
    return " or ".join(n for n, _ in ways), " and ".join(t for _, t in ways)


def can_get(spec, who: str) -> str:
    """The condition under which `who` gets its block."""
    ways = room(spec)
    if ways is None:
        return f"a hole is large enough for {who}"
    return f"{who} can get a block, from a hole that is large enough for it or after {ways[0]} (see {ways[1]})"


def fit_summary(fit: str) -> str:
    return {"FIRST": "the first hole that is large enough", "BEST": "the smallest hole that is large enough",
            "WORST": "the largest hole"}[fit]


class MemoryDef(FeatureDef):
    NAME = "memory"
    TITLE = "Memory"
    ADDED = ("The machine now has a memory, and a new process that needs memory, by the new SPAWN key `mem`, gets a "
             "block of it before it enters the ready queue or waits until one is free")

    def sample_params(self, spec, rnd):
        return {"size": rnd.choice(SIZES), "fit": rnd.choice(FITS), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        changes = [ParamChange("fit", fit, f"A process now gets its block of memory from {fit_summary(fit)} instead "
                                           f"of {fit_summary(p['fit'])}") for fit in FITS if fit != p["fit"]]
        if p["order"] == "STRICT":
            changes.append(ParamChange("order", "FIT", "A process that waits for memory now gets its block as soon "
                                                       "as a hole is large enough for it, also while processes before "
                                                       "it in the memory queue still wait"))
        else:
            changes.append(ParamChange("order", "STRICT", "The processes that wait for memory now get their blocks "
                                                          "strictly in queue order, and a new process waits while "
                                                          "another one waits"))
        return changes

    def section(self, spec, p):
        size = p["size"]
        fork = spec.has("fork")
        child = (" A child that an F instruction creates needs as many units as the process that created it, and no "
                 "memory when that process needs none." if fork else "")
        event = "its `ARRIVE` event, or the `FORK` event that created it," if fork else "its `ARRIVE` event,"
        ways = room(spec)
        if p["order"] == "STRICT":
            now = f"When no other process waits for memory and {can_get(spec, 'it')}"
            stuck = ("no hole is large enough for the first process" if ways is None else
                     f"the first process cannot get a block, even after {ways[0]}")
            again = (f"While the memory queue is not empty and {can_get(spec, 'its first process')}, that process "
                     f"gets its block. When {stuck}, the processes after it keep waiting, even when a hole is large "
                     "enough for them.")
        else:
            now = f"When {can_get(spec, 'it')}, whether other processes wait for memory or not"
            each = ("when a hole is large enough for it at its try, with the holes that the processes before it left"
                    if ways is None else
                    "when it can get one at its try, from a hole that is large enough for it with the holes that the "
                    f"processes before it left, or after {ways[0]} (see {ways[1]})")
            again = ("The processes of the memory queue try one after another, in queue order. Each one gets its "
                     f"block {each}, and otherwise it stays in the memory queue.")
        tail = ", also a child that an F instruction created," if fork else ""
        limit = (" Whenever a process gets its block, at once or after it waited, the process limit can hold it "
                 "before it enters the ready queue (see Process limit)." if spec.has("maxprocs") else "")
        return "\n\n".join([
            f"The machine has a memory of {size} units, with the addresses 0 to {size - 1}. The key `mem=<k>` of a "
            "SPAWN command says that its process needs k units. A process that a SPAWN command without `mem` "
            f"creates needs no memory.{child} A process that needs no memory never waits for memory, and the rest "
            "of this section does not apply to it.",
            "A process that needs k units gets a block: k units with consecutive addresses, which it holds until it "
            "terminates. A unit is free when no block holds it. A hole is a longest run of free units with "
            "consecutive addresses: the units next to a hole are held, or outside the memory. A hole is large "
            "enough for a process when it has at least as many units as the process needs. A process gets its "
            f"block from {fit_text(p)}: the block starts at the first address of that hole.",
            f"A new process that needs memory tries to get its block right after {event} before it enters the ready "
            f"queue. {now}, it gets its block: the simulator writes `ALLOC <process> <address>`, where the address "
            "is the first address of the block, and the process goes on to enter the ready queue. Otherwise it "
            "waits for memory: the simulator writes `MEM_WAIT <process>`, and the process enters the state "
            "`MEMWAIT`, at the tail of the memory queue. The memory queue holds the processes in the state "
            "`MEMWAIT`, in queue order.",
            "The processes of the memory queue try again to get their blocks whenever a process terminates (see "
            f"Termination). {again} A process that gets its block this way leaves the memory queue: the simulator "
            "writes `ALLOC <process> <address>`, and the process goes on to enter the ready queue at its "
            f"tail{tail} before the next process of the queue tries.{limit}",
        ])

    def spawn_keys(self, spec, p):
        return [("mem=<units>", f"In `mem=<units>`, the units are a number from 1 to {p['size']}.")]

    def events(self, spec, p):
        return [Event("ALLOC", "process, address", "The process got its block of memory, which starts at the address."),
                Event("MEM_WAIT", "process", "The process waits for memory." if spec.has("swap") else
                      "The new process waits for memory.")]

    def states(self, spec, p):
        if spec.has("swap"):
            return [("MEMWAIT", "it waits for memory in the memory queue")]
        return [("MEMWAIT", "it waits for memory and has not entered the ready queue yet")]

    def ready_entries(self, spec, p):
        return ["when it gets its block after it waited for memory"]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["A new process that needs memory gets its block or waits for memory before it enters the "
                             "ready queue (see Memory)."]}

    def termination(self, spec, p):
        return ["When the process waits for memory, it leaves the memory queue. When it holds a block, the block "
                "becomes free. Then, whether the process needed memory or not, the processes of the memory queue try "
                "again to get their blocks (see Memory)."]

    def proc_fields(self, spec, p):
        if spec.has("compaction") or spec.has("swap"):
            return ["block is the address of the latest `ALLOC` event of the process, or `-` when it has none; a "
                    "process keeps this field after it terminated" + (
                        ", and a move of its block (see Compaction) does not change it" if spec.has("compaction")
                        else "")]
        return ["block is the first address of the block of memory that the process got, or `-` when it got none; "
                "a process keeps this field after it terminated"]

    def spawn_fields(self, gen, p, name, focus):
        focus = focus or any(gen.focused(f) for f in PRESSING)
        if not gen.chance(0.9 if focus else 0.6):
            return []
        size = p["size"]
        units = gen.rnd.randint(2, size // 2) if focus else gen.rnd.randint(1, size // 3)
        return [f"mem={units}"]
