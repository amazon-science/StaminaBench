"""WIP limit: at most `limit` jobs that RELEASE commands created are in the factory at once; a new job beyond the
limit waits in the waitlist until another one leaves the factory, when it terminates or, by a parameter, when it
starts its last operation."""

from ..feature import Feature

WAITLISTED = "WAITLISTED"


class Conwip(Feature):
    NAME = "conwip"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.released = set()  # the jobs that RELEASE commands created
        self.inside = set()  # the jobs in the factory
        self.waitlist = []  # the jobs in the state WAITLISTED, in the order in which they entered it

    def on_release(self, job, fields):
        self.released.add(job)

    def hold_arrival(self, job):
        if job not in self.released:
            return False
        if len(self.inside) < self.params["limit"] and not self.waitlist:
            self.inside.add(job)
            return False
        self.sim.emit("WAITLIST", job.name)
        job.state = WAITLISTED
        self.waitlist.append(job)
        return True

    def next_job(self):
        if self.params["pick"] == "FIFO":
            return self.waitlist[0]
        return sorted(self.waitlist, key=lambda j: -self.sim.rank(j))[0]  # stable: waitlist order among ties

    def leave(self, job):
        """`job` leaves the factory, and the waitlisted jobs are admitted while the limit allows it."""
        self.inside.remove(job)
        while self.waitlist and len(self.inside) < self.params["limit"]:
            nxt = self.next_job()
            self.waitlist.remove(nxt)
            self.inside.add(nxt)
            self.sim.emit("ADMIT", nxt.name)
            self.sim.admit(nxt, after=self)

    def on_start(self, job, machine):
        if self.params["free"] == "LAST" and job in self.inside and job.pc == len(job.route) - 1:
            self.leave(job)

    def on_terminate(self, job):
        if job in self.waitlist:
            self.waitlist.remove(job)
        elif job in self.inside:
            self.leave(job)
