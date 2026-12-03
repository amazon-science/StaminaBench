"""Job ranking: report lines `RANK <n> <job> <value>` for the first `k` jobs in the state DONE by a measure (their
flow time, queue time, or idle time: flow minus work minus queue), the largest first, ties by creation order or by
name."""

from ..core_names import DONE
from ..feature import Feature


class Ranking(Feature):
    NAME = "ranking"

    def value(self, job):
        flow = job.finish - job.created
        if self.params["measure"] == "FLOW":
            return flow
        if self.params["measure"] == "QUEUE":
            return job.queue_time
        return flow - job.work - job.queue_time  # IDLE

    def report(self):
        done = [j for j in self.sim.jobs if j.state == DONE]  # creation order
        if self.params["ties"] == "CREATION":
            ranked = sorted(done, key=lambda j: (-self.value(j), j.order))
        else:
            ranked = sorted(done, key=lambda j: (-self.value(j), j.name))
        return [f"RANK {n} {j.name} {self.value(j)}" for n, j in enumerate(ranked[:self.params["k"]], 1)]
