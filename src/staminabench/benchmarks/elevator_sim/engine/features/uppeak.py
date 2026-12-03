"""Uppeak: while passengers crowd at the lobby, the group is in up-peak and sends its idle cars there."""

from ..core_names import IDLE
from .parking import Sending, resting

LOBBY = 0


class Uppeak(Sending):
    NAME = "uppeak"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.peak = False
        self.peaks = 0  # PEAK UP events
        self.peak_ticks = 0  # ticks of up-peak the group counted

    def opens(self):
        return self.params["mode"] == "OPEN"

    def on_step(self, step):
        super().on_step(step)
        if step != "TALLY":
            return
        sim = self.sim
        waiting = len(sim.hall[LOBBY])
        if not self.peak and waiting >= self.params["on"]:
            self.peak = True
            self.peaks += 1
            sim.emit("PEAK", "UP")
        elif self.peak and waiting == 0:
            self.peak = False
            self.sent.clear()
            sim.emit("PEAK", "OFF")
        if not self.peak:
            return
        for car in sim.cars:
            if car.state == IDLE and car.floor != LOBBY and not sim.stops(car) and not resting(sim, car):
                sim.emit("LOBBY", car.name)
                self.sent[car] = LOBBY
        self.peak_ticks += 1

    def dwell_ticks(self, car, ticks):
        if self.params["mode"] == "HOLD" and self.peak and car.floor == LOBBY:
            return ticks + self.params["hold"]
        return ticks

    def report(self):
        return [f"PEAKS {self.peaks} {self.peak_ticks}"]
