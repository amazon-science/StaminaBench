"""Reserve: at a station with at least two machines, one machine is kept for urgent jobs (effective priority `prio`
or more urgent). By `kept`, it is the last idle machine (LAST: a job that is not urgent cannot start when exactly one
machine of the station is idle; preemption is not restricted) or the machine of the highest number (TOP: a job that
is not urgent never starts on it, also not by preemption)."""

from ..feature import Feature


class Reserve(Feature):
    NAME = "reserve"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.kept = {s: 0 for s in sim.stations}  # ticks at the end of whose dispatch step the kept machine was idle
        # while a job that is not urgent was queued

    def urgent(self, job):
        return self.sim.rank(job) >= self.sim.rank_of(self.params["prio"])

    def kept_machine(self, station):
        """The machine of `station` kept for urgent jobs at this moment, or None."""
        machines = self.sim.station_machines(station)
        if len(machines) < 2:
            return None
        if self.params["kept"] == "TOP":
            return machines[-1]
        idle = self.sim.idle_machines(station)
        return idle[0] if len(idle) == 1 else None

    def can_start(self, job, machine):
        if self.urgent(job):
            return True
        if self.params["kept"] == "LAST" and machine.job is not None:  # a preemption takes no idle machine
            return True
        return machine is not self.kept_machine(machine.station)

    def on_step(self, step):
        if step != "DISPATCH":
            return
        for station in self.sim.stations:
            machine = self.kept_machine(station)
            if (machine is not None and machine in self.sim.idle_machines(station)
                    and any(not self.urgent(j) for j in self.sim.queues[station])):
                self.kept[station] += 1

    def report(self):
        return [f"RESERVE {s} {self.kept[s]}" for s in self.sim.stations]
