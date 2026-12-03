"""Splitting: the step S<n> splits a job into n lots, the job and n - 1 children with the rest of its route. The
children go on before the job, or after it (parameter `first`), and enter their first queue at its tail or head."""

from ..feature import Feature


class Split(Feature):
    NAME = "split"
    STEPS = ("S",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.created = {}  # job -> number of children it created
        self.fresh = set()  # children that have not entered a queue yet

    def step(self, job, op, arg):
        children = []
        for _ in range(arg - 1):
            k = self.created.get(job, 0) + 1
            self.created[job] = k
            prio = job.prio if self.params["prio"] == "SAME" else self.sim.lowered(job.prio, 1)
            child = self.sim.create(f"{job.name}.{k}", prio, job.route[job.pc:], parent=job)
            for f in self.sim.features:
                f.on_create(child, job)
            self.sim.emit("SPLIT", job.name, child.name)
            self.fresh.add(child)
            children.append(child)
        for f in self.sim.features:
            f.on_split(job, children)
        job_first = self.params["first"] == "JOB"
        if job_first:  # the step after S is an operation: the job moves to its station, as proceed would
            self.sim.move(job)
        for child in children:
            self.sim.admit(child)
        return job_first

    def queue_head(self, job, station, how):
        return job in self.fresh and self.params["queue"] == "HEAD"

    def on_queue(self, job, station, how):
        self.fresh.discard(job)
