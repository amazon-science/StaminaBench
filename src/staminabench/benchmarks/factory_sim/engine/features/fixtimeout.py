"""Fixture timeouts: a job that waits for a fixture waits at most `timeout` ticks. Its timeout is a timer of the core,
so that it takes its turn in the wakeups step among the waits that end there: in the order in which the waits began
(BEGUN), or before (FIRST) or after (LAST) the others. When its turn comes and it still waits, it leaves the wait
queue with `TIMEOUT`, and its wait ends (WAKE) or it is scrapped (SCRAP)."""

from ..core_names import SCRAPPED
from ..feature import Feature

# Added to the wait number of a timeout, so that the wakeups step sorts it before or after every other wait.
OFFSETS = {"BEGUN": 0, "FIRST": -10 ** 9, "LAST": 10 ** 9}


class Fixtimeout(Feature):
    NAME = "fixtimeout"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.timer = {}  # job -> its timer in sim.timers, while it waits for a fixture
        self.timeouts = {}  # job -> number of its timeouts

    def on_wait(self, job):
        """The fixtures feature puts a job in a wait queue before it begins to wait, so a job that begins to wait
        while it is in one waits for a fixture."""
        if self.sim.feature("fixtures").waiting_for(job) is None:
            return
        self.sim.wait_no += 1
        timer = [self.sim.t + self.params["timeout"], self.sim.wait_no + OFFSETS[self.params["order"]], job,
                 "FIXTURE"]
        self.sim.timers.append(timer)
        self.timer[job] = timer

    def wake_instead(self, job):
        """A job that waits for a fixture wakes either because it took one (the fixtures feature took it out of the
        wait queue first) or because its timer is due and it is still in the wait queue: it times out."""
        timer = self.timer.pop(job, None)
        if timer is None:
            return False
        fixtures = self.sim.feature("fixtures")
        k = fixtures.waiting_for(job)
        if k is None:
            self.sim.timers.remove(timer)
            return False
        self.sim.emit("TIMEOUT", job.name, k)
        fixtures.waiters[k].remove(job)
        self.timeouts[job] = self.timeouts.get(job, 0) + 1
        if self.params["mode"] == "SCRAP":
            self.sim.terminate(job, SCRAPPED)
            return True
        return False

    def on_terminate(self, job):
        self.timer.pop(job, None)  # the core dropped its timer

    def job_fields(self, job):
        return (self.timeouts.get(job, 0),)
