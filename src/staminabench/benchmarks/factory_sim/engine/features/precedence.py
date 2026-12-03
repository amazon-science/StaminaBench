"""Precedence: the release key `after` names the predecessor of a job. A job that a RELEASE command created, about to
move to the station of its first operation while its predecessor has not terminated, waits for it (WAIT AFTER). When
the predecessor terminates, the jobs that wait for it go on, in the order in which they began to wait (FIFO) or the
most urgent first (PRIORITY); by `ends` DONE, only a predecessor that is DONE lets them go on, and they are cancelled
otherwise. A job whose wait ended goes on to the features after this one (pallets) before it moves."""

from ..core_names import CANCELLED, DONE, TERMINATED, WAITING
from ..feature import Feature


class Precedence(Feature):
    NAME = "precedence"
    RELEASE_KEYS = ("after",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.after = {}  # job -> the name of its predecessor
        self.waiters = {}  # predecessor -> the jobs that wait for it, in the order in which they began to wait
        self.waiting = set()  # the jobs that wait for their predecessors
        self.cleared = set()  # jobs whose wait ended and that have not gone on with their route yet
        self.ticks = {}  # job -> run steps in which it waited for its predecessor

    def on_release(self, job, fields):
        if "after" in fields:
            self.after[job] = fields["after"]

    def lets_go(self, predecessor):
        return self.params["ends"] == "ANY" or predecessor.state == DONE

    def hold_arrival(self, job):
        predecessor = self.sim.by_name.get(self.after.get(job))
        if predecessor is None:  # no key, or no job of that name has been created
            return False
        if predecessor.state in TERMINATED:
            if self.lets_go(predecessor):
                return False
            self.sim.terminate(job, CANCELLED)
            return True
        self.waiters.setdefault(predecessor, []).append(job)
        self.waiting.add(job)
        self.sim.wait(job, "AFTER")
        return True

    def next_waiter(self, jobs):
        if self.params["order"] == "FIFO":
            return jobs[0]
        return sorted(jobs, key=lambda j: -self.sim.rank(j))[0]  # stable: wait order among equally urgent ones

    def hold_proceed(self, job):
        """A job whose wait ended goes on with its route: it passes the features after this one as a job that is
        about to move to the station of its first operation."""
        if job not in self.cleared:
            return False
        self.cleared.remove(job)
        self.sim.admit(job, after=self)
        return True

    def on_step(self, step):
        if step == "RUN":
            for job in self.waiting:
                self.ticks[job] = self.ticks.get(job, 0) + 1

    def on_terminate(self, job):
        self.waiting.discard(job)
        self.cleared.discard(job)
        for jobs in self.waiters.values():
            if job in jobs:
                jobs.remove(job)
        jobs = self.waiters.pop(job, [])
        go = self.lets_go(job)
        while True:
            # A terminated job waits for nothing: skip those that the earlier ones made terminate, and a job whose own
            # clean-up set off this one before the step in which it no longer waits for its predecessor.
            jobs = [j for j in jobs if j.state not in TERMINATED]
            if not jobs:
                break
            waiter = self.next_waiter(jobs)
            jobs.remove(waiter)
            self.waiting.discard(waiter)
            assert waiter.state == WAITING, f"{waiter.name} waits for {job.name} in the state {waiter.state}"
            if go:
                self.cleared.add(waiter)
                self.sim.wake(waiter)
            else:
                self.sim.terminate(waiter, CANCELLED)

    def job_fields(self, job):
        return (self.ticks.get(job, 0),)
