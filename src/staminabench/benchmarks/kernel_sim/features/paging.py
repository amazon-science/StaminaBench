"""Paging (see engine/features/paging.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.paging import PAGES
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

REPLACES = ("FIFO", "LRU")
FRAMES = (2, 3, 4, 5)
MAX_FRAMES = 8
FAULT_TICKS = (1, 2, 3, 4)


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def frames_text(n: int) -> str:
    return "1 frame" if n == 1 else f"{n} frames"


def victim_text(p) -> str:
    if p["replace"] == "FIFO":
        return "the page that went into its frame first, among the pages that are in frames"
    return ("the least recently touched page, the one whose last touch came first, among the pages that are in "
            "frames")


def replace_summary(replace: str) -> str:
    return {"FIFO": "the page that has been in a frame the longest",
            "LRU": "the least recently touched page"}[replace]


class PagingDef(FeatureDef):
    NAME = "paging"
    TITLE = "Paging"
    ADDED = ("Processes now touch pages with the new instruction T, and a touch of a page that is in no frame is a "
             "fault that blocks the process")

    def sample_params(self, spec, rnd):
        return {"frames": rnd.choice(FRAMES), "replace": rnd.choice(REPLACES), "fault": rnd.choice(FAULT_TICKS)}

    def param_changes(self, spec, p, rnd):
        replace = "LRU" if p["replace"] == "FIFO" else "FIFO"
        frames = rnd.choice([f for f in (p["frames"] - 1, p["frames"] + 1) if 1 <= f <= MAX_FRAMES])
        fault = rnd.choice([f for f in FAULT_TICKS if f != p["fault"]])
        return [
            ParamChange("replace", replace, f"A fault now evicts {replace_summary(replace)} instead of "
                                            f"{replace_summary(p['replace'])}"),
            ParamChange("frames", frames, f"The machine now has {frames_text(frames)} instead of {p['frames']}"),
            ParamChange("fault", fault, f"A fault now blocks its process for {ticks_text(fault)} instead of "
                                        f"{ticks_text(p['fault'])}"),
        ]

    def section(self, spec, p):
        devices = (" A fault is not an I/O request: no device serves it, also for a process with a device."
                   if spec.has("devices") else "")
        child = (" A child that an F instruction creates starts with none of its pages in frames." if spec.has("fork")
                 else "")
        return "\n\n".join([
            f"Every process has {PAGES} pages, numbered from 1 to {PAGES}. The pages of different processes are "
            "different pages: page 2 of one process is not page 2 of another. The machine has "
            f"{frames_text(p['frames'])}, which all processes share. A frame is free or holds one page. A page is in a "
            f"frame from the touch that faulted on it until it is evicted or its process terminates.{child}",
            "An instruction `T<p>` touches page p of the process. When the page is in a frame, the touch is a hit: "
            "nothing is written, and the process goes on. Otherwise the touch is a fault: the simulator writes "
            "`FAULT <process> <p>`. When no frame is free, the simulator then evicts "
            f"{victim_text(p)}: that page leaves its frame, and the simulator writes `EVICT <owner> <page>`, where "
            "the owner is the process of the page. Then the page of the touch goes into a free frame, and the "
            "process blocks: the simulator writes `BLOCK <process> PAGE`, and the process leaves its CPU. Its wait "
            f"ends at tick t + {p['fault']}, where t is the tick of the completion step in which it took the "
            f"instruction.{devices}",
            "The touches of all processes happen one after another, in the order in which the processes take their "
            "T instructions in the completion steps. A hit and a fault are both touches of the page.",
        ])

    def workload_notes(self, spec, p):
        return [f"In the instruction `T<p>`, p is a page number from 1 to {PAGES}."]

    def events(self, spec, p):
        return [Event("FAULT", "process, page", "The process touched its page, which was in no frame."),
                Event("EVICT", "process, page", "The page of the process left its frame.")]

    def instructions(self, spec, p):
        return ["`T<p>`: touch page p. The process goes on when the page is in a frame, and else it faults and "
                "blocks (see Paging)."]

    def block_reasons(self, spec, p):
        return [("PAGE", "a fault of a T instruction")]

    def termination(self, spec, p):
        return ["The pages of the process that are in frames leave them, and the simulator writes no `EVICT` for "
                "them."]

    def proc_fields(self, spec, p):
        return ["faults is the number of faults of the process"]

    def shape_program(self, gen, p, prog, focus):
        pages = gen.rnd.sample(range(1, PAGES + 1), gen.rnd.randint(1, 3))
        n = gen.rnd.randint(2, 4) if focus else (gen.rnd.randint(1, 2) if gen.chance(0.4) else 0)
        for _ in range(n):
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), f"T{gen.rnd.choice(pages)}")
        return prog
