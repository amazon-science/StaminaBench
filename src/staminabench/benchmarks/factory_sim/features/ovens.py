"""Ovens (see engine/features/ovens.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import ticks_text

BAKES = ("BATCH", "OWN")
FILLS = ("FIFO", "PRIORITY")
CAPACITIES = (2, 3)
MIN_WAIT, MAX_WAIT = 2, 5


def bake_summary(new: str) -> str:
    if new == "OWN":
        return ("Each job of a batch in the oven now leaves it when its own bake time is over, instead of when the "
                "batch ends")
    return ("The jobs of a batch in the oven now leave it together when the batch ends, instead of each one when its "
            "own bake time is over")


def fill_text(fill: str) -> str:
    if fill == "FIFO":
        return "the first jobs of the oven queue, whatever their urgency"
    return "the most urgent jobs of the oven queue"


class OvensDef(FeatureDef):
    NAME = "ovens"
    TITLE = "Ovens"
    ADDED = "The factory now has an oven, which bakes jobs in batches with the new step V"

    def sample_params(self, spec, rnd):
        return {"capacity": rnd.choice(CAPACITIES), "maxwait": rnd.randint(MIN_WAIT, MAX_WAIT),
                "bake": rnd.choice(BAKES), "fill": rnd.choice(FILLS)}

    def param_changes(self, spec, p, rnd):
        bake = "OWN" if p["bake"] == "BATCH" else "BATCH"
        fill = "PRIORITY" if p["fill"] == "FIFO" else "FIFO"
        capacity = 5 - p["capacity"]
        maxwait = rnd.choice([v for v in range(MIN_WAIT, MAX_WAIT + 1) if v != p["maxwait"]])
        return [
            ParamChange("bake", bake, bake_summary(bake)),
            ParamChange("fill", fill, f"A batch of the oven now takes {fill_text(fill)}, instead of "
                                      f"{fill_text(p['fill'])}"),
            ParamChange("capacity", capacity, f"The oven now bakes batches of at most {capacity} jobs instead of "
                                              f"{p['capacity']}"),
            ParamChange("maxwait", maxwait, f"The oven now starts a batch when the job at the head of its queue has "
                                            f"waited {ticks_text(maxwait)}, instead of {ticks_text(p['maxwait'])}"),
        ]

    def section(self, spec, p):
        c, w = p["capacity"], p["maxwait"]
        if p["fill"] == "FIFO":
            fill = (f"The batch takes the first {c} jobs of the oven queue, or all of them when the queue holds fewer, "
                    "and its batch order is their queue order.")
        else:
            fill = (f"The batch takes the {c} most urgent jobs of the oven queue, or all of them when the queue holds "
                    "fewer, and its batch order puts the more urgent jobs first. Among equally urgent jobs, the one "
                    "that comes first in the oven queue is taken first and comes first in batch order. The urgency of "
                    "a job is that of its effective priority at that moment (see Jobs), and the tie-break of the "
                    "dispatching rule plays no part.")
        if p["bake"] == "BATCH":
            bake = "The bake of every job of the batch ends with the batch, at tick t + N."
        else:
            bake = ("The bake of each job of the batch ends at tick t + n, where n is its own bake time, so that a job "
                    "can leave the oven before the batch ends. The batch still ends at tick t + N.")
        return "\n".join([
            f"The factory has an oven, which bakes jobs in batches of at most {c} jobs. A job that takes the step "
            "`V<n>` waits for the oven (see Routes): it joins the tail of the oven queue, which holds the jobs that "
            "wait for the oven and are not in it, in queue order, and its bake time is n. The oven is free, or it "
            "bakes a batch of jobs, which are in the oven. While it bakes a batch, it takes no other job. The batches "
            "are numbered 1, 2, and so on, in the order in which they start.",
            "",
            "The waits for the oven end only in the oven step, which comes at the end of the wakeups step (see "
            "Ticks). In the oven step of tick t:",
            "",
            "1. When the oven bakes a batch, the jobs of the batch whose bake ends at tick t leave the oven, one after "
            "another in batch order, and the wait of each one ends, so that it wakes (see Jobs). Each one wakes and "
            "goes on completely before the next one. Then, when the batch ends at tick t, the simulator writes "
            "`OVEN_END <batch>`, with the number of the batch, and the oven is free.",
            "2. Then, when the oven is free and the oven queue is not empty, the oven starts a batch when the queue "
            f"holds at least {c} jobs or when the job at the head of the oven queue, the one that joined it first, "
            f"has waited at least {ticks_text(w)}: when t − b ≥ {w}, where b is the tick of the step in which that job "
            "took its V step. " + fill + " The jobs "
            "of the batch leave the oven queue and are in the oven. The batch bakes for N ticks, where N is the "
            "largest bake time of its jobs: it ends at tick t + N. The simulator writes `OVEN_START <batch> <jobs> "
            "<N>`, where batch is the number of the batch and jobs is the number of its jobs. " + bake,
            "",
            "A batch keeps baking until it ends, even when some or all of its jobs have left the oven or "
            "terminated (see Termination). The simulation does not wait for a batch: when it ends while a batch "
            "bakes (see Ticks), that batch has no `OVEN_END` event.",
        ])

    def events(self, spec, p):
        return [Event("OVEN_START", "batch, jobs, ticks", "The oven started a batch of that many jobs, which bakes "
                                                          "for the ticks."),
                Event("OVEN_END", "batch", "The batch in the oven ended.")]

    def wait_reasons(self, spec, p):
        return [("OVEN", "a V step")]

    def steps(self, spec, p):
        return ["`V<n>`: bake for n ticks in the oven, n ≥ 1 (see Ovens). The job waits: the simulator writes `WAIT "
                "<job> OVEN`, and the job joins the tail of the oven queue. Its wait ends when its bake ends (see "
                "Ovens)."]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the oven step happens (see Ovens)."]}

    def termination(self, spec, p):
        return ["The job leaves the oven queue or the oven, if it is in one; a batch keeps baking without it."]

    def report_lines(self, spec, p):
        return ["`OVEN <batches> <jobs> <waiting>`, where batches is the number of batches that started, jobs is the "
                "number of jobs that these batches took, and waiting is the number of jobs in the oven queue at the "
                "end."]

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.85 if focus else 0.35):
                route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"V{gen.rnd.randint(1, 4)}")
        return route
