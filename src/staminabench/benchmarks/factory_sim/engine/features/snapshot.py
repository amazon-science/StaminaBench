"""Snapshots: the command SNAPSHOT writes, for each station, its queue (in rule order or queue order) and the jobs on
its machines, each job with its ticks left."""

from ..feature import Feature


def entry(job):
    return "-" if job is None else f"{job.name}:{job.left}"


class Snapshot(Feature):
    NAME = "snapshot"
    COMMANDS = ("SNAPSHOT",)

    def command(self, name, fields):
        for station in self.sim.stations:
            jobs = self.ordered(station)
            self.sim.emit("SNAP_QUEUE", station, ",".join(entry(j) for j in jobs) if jobs else "-")
            for machine in self.sim.station_machines(station):
                if machine.job is not None or self.params["idle"] == "WRITE":
                    self.sim.emit("SNAP_MACHINE", machine.name, entry(machine.job))

    def ordered(self, station):
        """The jobs of the queue of `station` in the order of the snapshot. In rule order, the jobs that the rule
        order leaves out (held jobs) come last in queue order, whatever their order among themselves in the core's
        rule order."""
        queue = self.sim.queues[station]
        if self.params["order"] == "QUEUE":
            return list(queue)
        out = [j for j in queue if any(f.left_out(j) for f in self.sim.features)]
        return [j for j in self.sim.rule_order(station) if j not in out] + out
