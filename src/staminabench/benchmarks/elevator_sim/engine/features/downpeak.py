"""Down-peak: while down calls crowd the floors above the lobby, the group is in down-peak and sends its idle cars up
to the top floor or to the highest down call.

The module also holds what the three idle-car features Downpeak, Homing and Spread share: the free cars, the
floors a car can be sent to and whether the group is in a peak mode.
"""

from ..core_names import DOWN, IDLE
from .parking import Sending, resting


def free(sim, car):
    """Whether `car` is idle with no work: `IDLE`, with no stops, and not resting for the night."""
    return car.state == IDLE and not sim.stops(car) and not resting(sim, car)


def sendable(sim, car):
    """The floors that `car` can be sent to: every floor, and for the express car only the floors it serves."""
    express = sim.feature("express")
    if express is not None and car is express.car():
        return [f for f in range(sim.n_floors) if express.serves(f)]
    return list(range(sim.n_floors))


def in_peak(sim):
    """Whether the group is in up-peak or in down-peak, as the rules of the tally step left it so far."""
    return any(f is not None and f.peak for f in (sim.feature("uppeak"), sim.feature("downpeak")))


def at_parking_floor(sim, car):
    """Whether parking is on and the floor of `car` is its parking floor."""
    parking = sim.feature("parking")
    return parking is not None and parking.parking_floor(car) == car.floor


class Downpeak(Sending):
    NAME = "downpeak"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.peak = False
        self.peaks = 0  # DOWNPEAK ON events
        self.peak_ticks = 0  # ticks of down-peak the group counted
        self.uppers = 0  # UPPER events

    def opens(self):
        return self.params["arrive"] == "OPEN"

    def down_calls(self):
        """The floors above the lobby whose DOWN call is on."""
        return [f for f in range(1, self.sim.n_floors) if self.sim.call_on(f, DOWN)]

    def peak_floor(self, car):
        floors = sendable(self.sim, car)
        if self.params["floor"] == "HIGHEST":
            calls = self.down_calls()
            floors = [f for f in floors if f in calls]
        return max(floors, default=None)

    def on_step(self, step):
        super().on_step(step)
        if step != "TALLY":
            return
        sim = self.sim
        calls = len(self.down_calls())
        if not self.peak and calls >= self.params["on"]:
            self.peak = True
            self.peaks += 1
            sim.emit("DOWNPEAK", "ON")
        elif self.peak and calls == 0:
            self.peak = False
            self.sent.clear()
            sim.emit("DOWNPEAK", "OFF")
        if not self.peak:
            return
        uppeak = sim.feature("uppeak")
        if uppeak is None or not uppeak.peak:  # up-peak wins
            for car in sim.cars:
                floor = self.peak_floor(car)
                if free(sim, car) and floor is not None and floor != car.floor:
                    sim.emit("UPPER", car.name, floor)
                    self.uppers += 1
                    self.sent[car] = floor
        self.peak_ticks += 1

    def report(self):
        return [f"DOWNPEAKS {self.peaks} {self.peak_ticks} {self.uppers}"]
