"""Quota: each station starts at most `q` operations in each window of `w` ticks, the windows starting at the
multiples of w. By `mode`, every START counts (ALL), or only the first START of a job since it moved to the station
for its operation (NEW). The START that makes the count reach q writes QUOTA, and the station then starts no job and
no job preempts there until the next window."""

from ..feature import Feature


class Quota(Feature):
    NAME = "quota"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.window = {s: None for s in sim.stations}  # the window of the last counted START of the station
        self.count = {s: 0 for s in sim.stations}  # counted STARTs of the station in that window
        self.reached = {s: 0 for s in sim.stations}  # QUOTA events
        self.counted = {s: 0 for s in sim.stations}  # counted STARTs over the run
        self.moved = set()  # the jobs that have not started their operation since they moved to its station

    def current(self, station):
        """The count of `station` in the window of this tick."""
        return self.count[station] if self.window[station] == self.sim.t // self.params["w"] else 0

    def full(self, station):
        return self.current(station) >= self.params["q"]

    def before_move(self, job, how):
        self.moved.add(job)

    def on_start(self, job, machine):
        new = job in self.moved
        self.moved.discard(job)
        if self.params["mode"] == "NEW" and not new:
            return
        station = machine.station
        self.count[station] = self.current(station) + 1
        self.window[station] = self.sim.t // self.params["w"]
        self.counted[station] += 1
        if self.count[station] == self.params["q"]:
            self.sim.emit("QUOTA", station)
            self.reached[station] += 1

    def on_terminate(self, job):
        self.moved.discard(job)

    def machine_usable(self, machine):
        return not self.full(machine.station)

    def may_preempt(self, first, victim):
        return not self.full(victim.machine.station)

    def report(self):
        return [f"QUOTAS {s} {self.reached[s]} {self.counted[s]}" for s in self.sim.stations]
