"""Fixture inheritance: a job that holds a fixture of a type whose wait queue is not empty gets the most urgent of its
priority and the priorities of the jobs that wait for it, or is raised by one level per such job; they wait for it
directly or through chains of holders. A JOB field sums, over the run steps, the levels it inherited."""

from ..feature import Feature


class Fixinherit(Feature):
    NAME = "fixinherit"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.levels = {}  # job -> the sum over the run steps of the levels by which inheritance made it more urgent

    def waiting_for(self, job):
        """The jobs that wait for `job`: those in the wait queues of the types of which it holds a fixture and, with
        chains, those that wait for these jobs in turn. Each job once, also through a cycle, and never `job`."""
        fixtures = self.sim.feature("fixtures")
        found = []
        frontier = [job]
        while frontier:
            holder = frontier.pop()
            for k in sorted(fixtures.held.get(holder, ())):
                for waiter in fixtures.waiters[k]:
                    if waiter is not job and waiter not in found:
                        found.append(waiter)
                        if self.params["reach"] == "CHAIN":
                            frontier.append(waiter)
        return found

    def priority(self, job, value):
        waiters = self.waiting_for(job)
        if self.params["mode"] == "LEVELS":
            return self.sim.raised(value, len(waiters))
        for waiter in waiters:
            value = self.sim.more_urgent(value, waiter.prio)
        return value

    def on_step(self, step):
        if step != "RUN":
            return
        for job in self.sim.live():
            # No feature before this one changes the effective priority, so its value before this rule is job.prio.
            gained = self.sim.rank_of(self.priority(job, job.prio)) - self.sim.rank_of(job.prio)
            self.levels[job] = self.levels.get(job, 0) + gained

    def job_fields(self, job):
        return (self.levels.get(job, 0),)
