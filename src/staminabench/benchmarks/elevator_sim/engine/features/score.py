"""Score: the dispatch policy SCORE gives a hall call to the car with the smallest score, its distance to the call
plus weighted riders and calls; every car sums its scores for the calls assigned to it."""

from ..core_names import MOVING, UP, beyond, opposite
from ..feature import Feature


class Score(Feature):
    NAME = "score"
    POLICIES = ("SCORE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.scored = {car: 0 for car in sim.cars}

    def away(self, car, floor):
        """Whether `car` moves away from `floor`: it is moving and `floor` is its floor or behind it."""
        return car.state == MOVING and (car.floor == floor or beyond(car.floor, floor, opposite(car.dir)))

    def distance(self, car, floor):
        """The distance of `car` to `floor`; with the measure TURN, a car moving away from it counts the trip to the
        end of the building in its direction and back."""
        if self.params["measure"] == "TURN" and self.away(car, floor):
            top = self.sim.n_floors - 1
            return (top - car.floor) + (top - floor) if car.dir == UP else car.floor + floor
        return self.sim.distance(car, floor)

    def score(self, car, floor, calls):
        return (self.distance(car, floor) + self.params["wr"] * self.sim.riders_count(car)
                + self.params["wc"] * calls)

    def pick(self, floor, direction, cars):
        return self.sim.best(cars, lambda c: self.score(c, floor, len(self.sim.calls_of(c))))

    def on_assign(self, floor, direction, car):
        # the score that the car had for the call right before the call became its call
        self.scored[car] += self.score(car, floor, len(self.sim.calls_of(car)) - 1)

    def car_fields(self, car):
        return [self.scored[car]]
