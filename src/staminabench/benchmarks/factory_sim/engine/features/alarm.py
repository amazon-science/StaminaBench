"""Alarm: queue alarms. At the end of the dispatch step, for each station in letter order, an alarm that is off goes
on when the length of the station (its queue, or by `count` LOAD its queue and its machines) is at least `level`, and
an alarm that is on goes off when the length is below `level` (by `clear` BELOW) or 0 (EMPTY)."""

from ..feature import Feature


class Alarm(Feature):
    NAME = "alarm"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.on = set()  # the stations whose alarm is on
        self.alarms = {s: 0 for s in sim.stations}  # ALARM events
        self.ticks = {s: 0 for s in sim.stations}  # run steps in which the alarm was on

    def length(self, station):
        n = len(self.sim.queues[station])
        if self.params["count"] == "LOAD":
            n += sum(1 for m in self.sim.station_machines(station) if m.job is not None)
        return n

    def clears(self, n):
        return n == 0 if self.params["clear"] == "EMPTY" else n < self.params["level"]

    def on_step(self, step):
        if step == "DISPATCH":
            for station in self.sim.stations:
                n = self.length(station)
                if station not in self.on and n >= self.params["level"]:
                    self.on.add(station)
                    self.alarms[station] += 1
                    self.sim.emit("ALARM", station, n)
                elif station in self.on and self.clears(n):
                    self.on.discard(station)
                    self.sim.emit("CLEAR", station, n)
        elif step == "RUN":
            for station in self.on:
                self.ticks[station] += 1

    def report(self):
        return [f"ALARMS {s} {self.alarms[s]} {self.ticks[s]}" for s in self.sim.stations]
