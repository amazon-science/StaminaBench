"""Batch processes: SPAWN key batch=1. Batch processes come last in policy order, never preempt, and are preempted by
the other processes under every policy."""

from ..feature import Feature


class Batch(Feature):
    NAME = "batch"
    SPAWN_KEYS = ("batch",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.batch = set()  # the batch processes

    def on_spawn(self, proc, fields):
        if "batch" in fields:
            self.batch.add(proc)

    def on_create(self, proc, parent):
        if parent in self.batch:
            self.batch.add(proc)

    def reorder(self, procs):
        return [p for p in procs if p not in self.batch] + [p for p in procs if p in self.batch]

    def may_preempt(self, first, victim):
        return first not in self.batch

    def preempt_victim(self, first, running):
        victims = [p for p in running if p in self.batch]
        if not victims:
            return None
        if self.params["victim"] == "CPU":
            return max(victims, key=lambda p: p.cpu)
        return min(victims, key=lambda p: (self.sim.rank(p), -p.cpu))
