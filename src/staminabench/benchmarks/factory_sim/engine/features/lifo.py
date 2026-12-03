"""Lifo: the rule LIFO, last in, first out. The entry of a queued job is its last QUEUE event. By `by` EVENT, the job
whose entry came last in the output comes first, so that no two jobs rank equal; by TICK, the jobs whose entries have
the latest tick come first, and jobs whose entries have the same tick rank equal (the tie-break of the rules)."""

from ..feature import Feature


class Lifo(Feature):
    NAME = "lifo"
    RULES = ("LIFO",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entries = 0  # the QUEUE events so far
        self.entry = {}  # job -> (tick, number) of its last QUEUE event

    def on_queue(self, job, station, how):
        self.entries += 1
        self.entry[job] = (self.sim.t, self.entries)

    def order(self, queue, station):
        part = 1 if self.params["by"] == "EVENT" else 0
        return self.sim.ranked(queue, lambda j: -self.entry[j][part])
