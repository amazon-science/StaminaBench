"""Swapping (see engine/features/swap.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.compaction import strict_note

PICKS = ("LARGEST", "SMALLEST")


def pick_text(p) -> str:
    if p["pick"] == "LARGEST":
        return "the candidate with the largest block, and among those with equally large blocks the one created first"
    return "the candidate with the smallest block, and among those with equally small blocks the one created first"


def pick_summary(pick: str) -> str:
    return {"LARGEST": "the blocked process with the largest block",
            "SMALLEST": "the blocked process with the smallest block"}[pick]


class SwapDef(FeatureDef):
    NAME = "swap"
    TITLE = "Swapping"
    REQUIRES = ("memory",)
    ADDED = ("When no hole is large enough for a process, blocked processes are now swapped out to make room, and "
             "they get a block again before they enter the ready queue")

    def sample_params(self, spec, rnd):
        return {"pick": rnd.choice(PICKS)}

    def param_changes(self, spec, p, rnd):
        new = "SMALLEST" if p["pick"] == "LARGEST" else "LARGEST"
        return [ParamChange("pick", new, f"Swapping now swaps out {pick_summary(new)} first, instead of "
                                         f"{pick_summary(p['pick'])}")]

    def section(self, spec, p):
        compaction = spec.has("compaction")
        cannot = (", and compaction cannot make one, because the memory has fewer free units in total than the "
                  "process needs (see Compaction)" if compaction else "")
        again = ("when a hole is large enough for the process, it gets its block; when no hole is large enough but "
                 "the memory has enough free units in total, the memory is compacted and the process gets its block "
                 "(see Compaction); otherwise" if compaction else
                 "when a hole is large enough for the process, it gets its block; otherwise")
        cont = (" The same holds for a swapped-out process that a CONT command continues from the state `STOPPED`, "
                "right after its `CONTINUED` event (see Stopping and continuing)." if spec.has("stop") else "")
        pages = (" Swapping does not touch the frames: the pages of a swapped-out process stay in their frames "
                 "(see Paging)." if spec.has("paging") else "")
        limit = (" A swapped-out process stays admitted (see Process limit): the process limit never holds it when "
                 "it gets its block." if spec.has("maxprocs") else "")
        return "\n\n".join([
            "Processes are swapped out when a process would get its block by the rules of Memory if a hole were "
            f"large enough for it, but no hole is large enough for it{cannot}.{strict_note(spec)} The candidates "
            "are the processes in the state `BLOCKED` that hold a block. The simulator swaps out "
            f"{pick_text(p)}: it writes `SWAP_OUT <process>`, and the block of that process becomes free. Then it "
            f"looks again: {again} it swaps out the next candidate, by the same rule, or, when no candidate is left, "
            "the process does not get its block. The processes swapped out for it stay swapped out in every case.",
            "A swapped-out process holds no block, so it is not a candidate. It stays `BLOCKED`, and its wait goes "
            f"on as before.{pages} When its wait ends, it wakes as the Processes section says, with its `WAKE` "
            "event, but it enters the ready queue only with a block: before it enters the ready queue, it gets a "
            "block or waits for memory as a new process that needs memory does (see Memory), with the units it "
            f"needed before.{cont}",
            "When it gets its block at once, the simulator writes `ALLOC <process> <address>` and then `SWAP_IN "
            "<process>`, the process is no longer swapped out, and it enters the ready queue as it was about to. "
            "Otherwise the simulator writes `MEM_WAIT <process>`, and the process enters the state `MEMWAIT`, at "
            "the tail of the memory queue. When it gets its block from the memory queue (see Memory), the simulator "
            "writes `ALLOC <process> <address>` and then `SWAP_IN <process>`, the process is no longer swapped out, "
            f"and it enters the ready queue at its tail.{limit}",
        ])

    def events(self, spec, p):
        return [Event("SWAP_OUT", "process", "The blocked process lost its block of memory to make room."),
                Event("SWAP_IN", "process", "The swapped-out process got a block again.")]

    def step_notes(self, spec, p):
        return {"WAKE": ["A swapped-out process that wakes gets a block or waits for memory before it enters the "
                         "ready queue (see Swapping)."]}

    def proc_fields(self, spec, p):
        return ["swaps is the number of times the process was swapped out"]
