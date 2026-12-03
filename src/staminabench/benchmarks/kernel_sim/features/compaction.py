"""Compaction (see engine/features/compaction.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

DIRECTIONS = ("DOWN", "UP")


def strict_note(spec) -> str:
    """For compaction and swapping: what the trigger means for a new process under the STRICT order of memory."""
    if spec.param("memory", "order") == "STRICT":
        return " So it never happens for a new process while other processes wait for memory."
    return ""


def direction_text(spec, p) -> str:
    if p["direction"] == "DOWN":
        return ("the block with the smallest address moves to address 0, and each other block moves to the address "
                "right after the end of the block before it, so that the free units form one hole at the end of the "
                "memory")
    last = spec.param("memory", "size") - 1
    return (f"the block with the largest address moves so that it ends at address {last}, and each other block moves "
            "so that it ends right before the start of the block after it, so that the free units form one hole "
            "that starts at address 0")


def direction_summary(direction: str) -> str:
    return {"DOWN": "the lowest addresses", "UP": "the highest addresses"}[direction]


class CompactionDef(FeatureDef):
    NAME = "compaction"
    TITLE = "Compaction"
    REQUIRES = ("memory",)
    ADDED = ("When no hole is large enough for a process but the memory has enough free units, the memory is now "
             "compacted first")

    def sample_params(self, spec, rnd):
        return {"direction": rnd.choice(DIRECTIONS)}

    def param_changes(self, spec, p, rnd):
        new = "UP" if p["direction"] == "DOWN" else "DOWN"
        return [ParamChange("direction", new, f"Compaction now moves the blocks to {direction_summary(new)} instead "
                                              f"of {direction_summary(p['direction'])}")]

    def section(self, spec, p):
        return "\n\n".join([
            "The memory is compacted when a process would get its block by the rules of Memory if a hole were "
            "large enough for it, but no hole is large enough for it, while the memory has at least as many free "
            f"units in total as the process needs.{strict_note(spec)}",
            "To compact the memory, the simulator writes `COMPACT <process>`, where the process is the one that "
            "needs the block. Then the blocks move together and keep their order by address: "
            f"{direction_text(spec, p)}. For each block whose first address changes, one after another in ascending "
            "order of address, the simulator writes `MOVE <owner> <address>`, where the owner is the process that "
            "holds the block and the address is the new first address of the block. Then the process gets its "
            "block at the first address of the hole: the simulator writes `ALLOC <process> <address>`, and the "
            "process goes on as Memory says.",
            "Every block that is held at that moment takes part, whatever the state of the process that holds it; "
            "the block of a process that terminates is held until the clean-up of its termination frees it (see "
            "Termination). A move changes nothing but the address of the block.",
        ])

    def events(self, spec, p):
        return [Event("COMPACT", "process", "The memory was compacted, so that the process gets its block."),
                Event("MOVE", "process, address", "The block of the process moved, and now starts at the address.")]
