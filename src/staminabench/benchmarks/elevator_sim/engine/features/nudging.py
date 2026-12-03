"""Nudging: a full car whose door a passenger left behind obstructs keeps its open ticks, and a car whose door has
been open for too long closes it at the start of its doors step, whatever keeps it open."""

from ..core_names import OPEN
from ..feature import Feature


class Nudging(Feature):
    NAME = "nudging"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # car -> its nudge count, 0 again at each CLOSE event
        self.boarded = {}  # car -> tick of the doors step in which a passenger last boarded it
        self.nudges = {}  # car -> NUDGE events

    def doors_instead(self, car):
        if car.state != OPEN or self.count.get(car, 0) < self.params["limit"] or car.left <= 0:
            return False
        self.sim.emit("NUDGE", car.name)
        self.nudges[car] = self.nudges.get(car, 0) + 1
        self.sim.close(car)
        return True

    def keeps_open_ticks(self, car):
        """The door is obstructed: the car has no room and a passenger who may board it was left behind."""
        sim = self.sim
        return not sim.has_room(car) and any(p.direction() == car.dir and sim.may_board(p, car)
                                             for p in sim.hall[car.floor])

    def on_board(self, p, car):
        self.boarded[car] = self.sim.t

    def open_ticks(self, car, ticks):
        if self.params["count"] == "QUIET" and self.boarded.get(car) == self.sim.t:
            self.count[car] = 0
        else:
            self.count[car] = self.count.get(car, 0) + 1
        return ticks

    def on_close(self, car):
        self.count[car] = 0

    def car_fields(self, car):
        return [self.nudges.get(car, 0)]
