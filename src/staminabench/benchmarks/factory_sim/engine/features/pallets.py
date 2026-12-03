"""Pallets: a job that a RELEASE command created takes a pallet when it is about to move to the station of its first
operation, and holds it until it terminates. It takes the free pallet with the lowest number (LOWEST) or the one free
the longest (LONGEST); with none free, it waits in the pallet queue (WAIT PALLET). A pallet is returned `ret` ticks
after its job terminates: in the clean-up when `ret` is 0, else at the start of tick f + ret. A returned pallet passes
to the first job of the pallet queue (FIFO) or the most urgent one (PRIORITY), or becomes free."""

from ..feature import Feature


class Pallets(Feature):
    NAME = "pallets"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        numbers = range(1, params["count"] + 1)
        self.released = set()  # the jobs that RELEASE commands created
        self.free_since = {k: 0 for k in numbers}  # free pallet -> the tick at which it became free
        self.holder = {}  # held pallet -> its job
        self.returns = []  # [tick, pallet] of the pallets in return
        self.queue = []  # the pallet queue: the jobs that wait for a pallet, in the order in which they joined it
        self.pallet = {}  # job -> the pallet it took
        self.uses = {k: 0 for k in numbers}
        self.held = {k: 0 for k in numbers}  # pallet -> run steps in which a job held it

    def on_release(self, job, fields):
        self.released.add(job)

    def pick_free(self):
        if self.params["pick"] == "LOWEST":
            return min(self.free_since)
        return min(self.free_since, key=lambda k: (self.free_since[k], k))

    def take(self, job, k):
        self.holder[k] = job
        self.pallet[job] = k
        self.uses[k] += 1
        self.sim.emit("PALLET", job.name, k)

    def hold_arrival(self, job):
        if job not in self.released:
            return False
        if self.free_since:
            k = self.pick_free()
            del self.free_since[k]
            self.take(job, k)
            return False
        self.queue.append(job)
        self.sim.wait(job, "PALLET")
        return True

    def next_taker(self):
        if self.params["order"] == "FIFO":
            return self.queue[0]
        return sorted(self.queue, key=lambda j: -self.sim.rank(j))[0]  # stable: queue order among equally urgent ones

    def give_back(self, k):
        self.sim.emit("RETURNED", k)
        if not self.queue:
            self.free_since[k] = self.sim.t
            return
        job = self.next_taker()
        self.queue.remove(job)
        self.take(job, k)
        self.sim.wake(job)

    def on_step(self, step):
        if step == "START":
            due = sorted(k for tick, k in self.returns if tick == self.sim.t)
            self.returns = [r for r in self.returns if r[0] != self.sim.t]
            for k in due:
                self.give_back(k)
        elif step == "RUN":
            for k in self.holder:
                self.held[k] += 1

    def on_terminate(self, job):
        if job in self.queue:
            self.queue.remove(job)
        k = self.pallet.get(job)
        if k is None or self.holder.get(k) is not job:
            return
        del self.holder[k]
        if self.params["ret"] == 0:
            self.give_back(k)
        else:
            self.returns.append([self.sim.t + self.params["ret"], k])

    def job_fields(self, job):
        return (self.pallet.get(job, "-"),)

    def report(self):
        return [f"PALLET {k} {self.uses[k]} {self.held[k]}" for k in self.uses]
