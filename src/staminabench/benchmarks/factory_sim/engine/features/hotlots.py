"""Hot lots: the RELEASE key `hot=1`. Hot jobs come first in rule order, a job that is not hot never preempts a hot
one, and, with `preempt`, a hot job first in rule order preempts a job that is not hot under every rule: the least
urgent one or the one with the most ticks left (`victim`)."""

from ..feature import Feature


class Hotlots(Feature):
    NAME = "hotlots"
    RELEASE_KEYS = ("hot",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.hot = set()

    def on_release(self, job, fields):
        if fields.get("hot") == "1":
            self.hot.add(job)

    def on_create(self, job, parent):
        # A child of an S step (whose parent is its job) is hot with its job; a replacement takes over nothing.
        if parent is not None and job.parent is parent and parent in self.hot:
            self.hot.add(job)

    def reorder(self, jobs, station):
        return [j for j in jobs if j in self.hot] + [j for j in jobs if j not in self.hot]

    def may_preempt(self, first, victim):
        return first in self.hot or victim not in self.hot

    def preempt_victim(self, first, busy):
        if not self.params["preempt"] or first not in self.hot:
            return None
        cold = [j for j in busy if j not in self.hot]
        if not cold:
            return None
        if self.params["victim"] == "URGENCY":
            return min(cold, key=lambda j: (self.sim.rank(j), -j.machine.index))
        return min(cold, key=lambda j: (-j.left, -j.machine.index))
