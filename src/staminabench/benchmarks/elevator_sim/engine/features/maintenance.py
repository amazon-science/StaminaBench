"""Maintenance: at regular ticks a car becomes due for maintenance; it delivers its riders, takes no more calls and
then stays in maintenance for some ticks, where it is or at the lobby."""

from ..core_names import IDLE, NONE
from ..feature import Feature

MAINT = "MAINT"


class Maintenance(Feature):
    NAME = "maintenance"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.due = set()  # the cars due for maintenance
        self.end_at = {}  # car -> tick at which its maintenance ends, while it is in maintenance
        self.mark = {car: 0 for car in sim.cars}  # car -> its floors travelled at its last MAINT event
        self.maint_ticks = {}  # car -> ticks at whose tally step it was in maintenance

    def on_step(self, step):
        t = self.sim.t
        if step == "MOTION":  # maintenance ends, then a car becomes due, at the start of the commands step
            for car in self.sim.cars:
                if self.end_at.get(car) == t:
                    del self.end_at[car]
                    car.state = IDLE
                    car.dir = NONE
                    car.idle_since = t
                    self.sim.emit("MAINT_END", car.name)
            first, period = self.params["first"], self.params["period"]
            if t >= first and (t - first) % period == 0:
                car = self.pick((t - first) // period)
                if car is not None:
                    self.due.add(car)
                    self.sim.emit("DUE", car.name)
                    for floor, direction in self.sim.calls_of(car):
                        self.sim.unassign(floor, direction)
        elif step == "TALLY":
            for car in self.end_at:
                self.maint_ticks[car] = self.maint_ticks.get(car, 0) + 1

    def free(self, car):
        return car not in self.due and car not in self.end_at

    def pick(self, k):
        """The car that becomes due at the k-th due tick (k = 0 for the first), or None."""
        cars = self.sim.cars
        if self.params["pick"] == "TURN":
            car = cars[k % len(cars)]
            return car if self.free(car) else None
        free = [c for c in cars if self.free(c)]
        if not free:
            return None
        return min(free, key=lambda c: (-(c.floors - self.mark[c]), c.index))

    def eligible(self, car, floor, direction):
        return self.free(car)

    def can_board(self, p, car):
        return car not in self.due

    def targets(self, car):
        return (0,) if self.params["where"] == "LOBBY" and car in self.due and not car.riders else ()

    def depart_instead(self, car):
        if car not in self.due or car.riders or (self.params["where"] == "LOBBY" and car.floor != 0):
            return False
        self.due.discard(car)
        car.state = MAINT
        car.dir = NONE
        self.end_at[car] = self.sim.t + self.params["ticks"]
        self.mark[car] = car.floors
        self.sim.emit("MAINT", car.name, car.floor)
        return True

    def car_fields(self, car):
        return [self.maint_ticks.get(car, 0)]
