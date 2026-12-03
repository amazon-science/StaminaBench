"""Buffers: every station's queue has a capacity. A job that moves to a station without room, or for which other jobs
are blocked, is blocked: it joins the station's blocked list and, when it was blocked right after its FINISH, holds
the machine it just left. Right before the dispatch step, blocked jobs go on with their moves while their stations
have room."""

from ..feature import Feature

BLOCKED = "BLOCKED"


class Buffers(Feature):
    NAME = "buffers"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.capacity = dict(zip(sim.stations, params["caps"]))
        self.blocked = {s: [] for s in sim.stations}  # station -> its blocked jobs, in the order they were blocked
        self.how = {}  # blocked job -> how of the move it was blocked in
        self.held = {}  # machine -> the blocked job that holds it
        self.finished = {}  # job -> the machine it left with FINISH in this completion step, until it waits
        self.blocks = {s: 0 for s in sim.stations}  # BLOCKED events per station
        self.ticks = {}  # job -> run steps in which it was blocked

    def count(self, station):
        """The jobs that count toward `station`: those in its queue and those that move to it."""
        moving = sum(1 for j in self.sim.live() if j.moving and j.operation()[0] == station)
        return len(self.sim.queues[station]) + moving

    def has_room(self, station):
        return self.count(station) < self.capacity[station]

    def hold_move(self, job, station, how):
        if station == job.at:  # it stays at the station of its last operation
            return False
        others = any(j.state == BLOCKED for j in self.blocked[station])
        if self.has_room(station) and not others:
            return False
        self.blocked[station].append(job)
        self.how[job] = how
        machine = self.finished.pop(job, None)
        if machine is not None:
            self.held[machine] = job
        job.state = BLOCKED
        self.blocks[station] += 1
        self.sim.emit("BLOCKED", job.name, station)
        return True

    def on_leave_machine(self, job, machine, how):
        if how == "FINISH":
            self.finished[job] = machine

    def on_wait(self, job):
        self.finished.pop(job, None)

    def machine_usable(self, machine):
        return machine not in self.held

    def release(self, job):
        """The machine that blocked `job` holds, if any, is no longer held: its last job left it now."""
        for machine, holder in list(self.held.items()):
            if holder is job:
                del self.held[machine]
                machine.idle_since = self.sim.t

    def next_blocked(self, station):
        jobs = self.blocked[station]
        if self.params["order"] == "FIFO":
            return jobs[0]
        return sorted(jobs, key=lambda j: -self.sim.rank(j))[0]  # stable: blocked order among equally urgent ones

    def unblock(self):
        for station in self.sim.stations:
            while self.blocked[station] and self.has_room(station):
                job = self.next_blocked(station)
                self.blocked[station].remove(job)
                self.sim.emit("UNBLOCKED", job.name)
                self.release(job)
                job.state = None
                self.sim.move(job, self.how.pop(job), after=self)

    def on_step(self, step):
        if step == "COMPLETION":
            self.finished.clear()
        elif step == "PRE_DISPATCH":
            self.unblock()
        elif step == "RUN":
            for jobs in self.blocked.values():
                for job in jobs:
                    self.ticks[job] = self.ticks.get(job, 0) + 1

    def leave(self, job):
        """`job` leaves the blocked list it is in, if any, and the machine it holds, if any, is no longer held."""
        for jobs in self.blocked.values():
            if job in jobs:
                jobs.remove(job)
        self.how.pop(job, None)
        self.release(job)

    def on_terminate(self, job):
        self.leave(job)
        self.finished.pop(job, None)

    def job_fields(self, job):
        return (self.ticks.get(job, 0),)

    def report(self):
        return [f"BUFFER {s} {self.blocks[s]} {len(self.blocked[s])}" for s in self.sim.stations]
