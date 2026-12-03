"""Pause: the commands PAUSE and RESUME. A paused station starts no job and no job preempts there; by `mode` STOP,
the jobs on its machines are not processed. A pause that no RESUME ends ends by itself `ticks` ticks after it began,
at the start of the tick. By `repeat` EXTEND, a PAUSE of a paused station begins its pause again."""

from ..feature import Feature


class Pause(Feature):
    NAME = "pause"
    COMMANDS = ("PAUSE", "RESUME")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.until = {}  # paused station -> the tick at whose start its pause ends by itself
        self.pauses = {s: 0 for s in sim.stations}  # PAUSED events
        self.ticks = {s: 0 for s in sim.stations}  # run steps in which the station was paused

    def paused(self, station):
        return station in self.until

    def command(self, name, fields):
        station = fields["station"]
        if name == "PAUSE":
            if station not in self.pauses or (self.paused(station) and self.params["repeat"] == "FAIL"):
                self.sim.emit("PAUSE_FAILED", station)
                return
            self.sim.emit("PAUSED", station)
            self.until[station] = self.sim.t + self.params["ticks"]
            self.pauses[station] += 1
        elif self.paused(station):
            self.resume(station)
        else:
            self.sim.emit("RESUME_FAILED", station)

    def resume(self, station):
        self.sim.emit("RESUMED", station)
        del self.until[station]
        for machine in self.sim.station_machines(station):
            if machine.job is None:
                machine.idle_since = self.sim.t  # for the IDLE machine choice, it is idle since the pause ended

    def on_step(self, step):
        if step == "START":
            for station in self.sim.stations:
                if self.until.get(station) == self.sim.t:
                    self.resume(station)
        elif step == "RUN":
            for station in self.until:
                self.ticks[station] += 1

    def machine_usable(self, machine):
        return not self.paused(machine.station)

    def may_preempt(self, first, victim):
        return not self.paused(victim.machine.station)

    def skips_tick(self, job, machine):
        """Asked in registry order after setups and warmup: their ticks go on at a paused station. It is pure, so that
        utilization can ask it too."""
        return self.params["mode"] == "STOP" and self.paused(machine.station)

    def report(self):
        return [f"PAUSES {s} {self.pauses[s]} {self.ticks[s]}" for s in self.sim.stations]
