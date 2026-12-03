"""Batching: the assignment step assigns the hall calls with no car only at the batch ticks, the multiples of
`period`; at the other ticks it assigns only the pressed calls of repress (ALL), and also those that lost their car
(NEW)."""

from ..feature import Feature


class Batching(Feature):
    NAME = "batching"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.had_car = set()  # the calls that have been assigned to a car since they last went on
        self.held = 0  # calls that the assignment steps between the batch ticks did not take

    def on_call_event(self, p):
        """A call goes on when its first passenger begins to wait: it has had no car since."""
        sim, direction = self.sim, p.direction()
        if [q for q in sim.hall[p.floor] if q.direction() == direction and sim.in_call(q)] == [p]:
            self.had_car.discard((p.floor, direction))

    def on_assign(self, floor, direction, car):
        self.had_car.add((floor, direction))

    def call_order(self, calls):
        if self.sim.t % self.params["period"] == 0:
            return calls
        repress = self.sim.feature("repress")
        pressed = repress.pressed if repress is not None else []
        taken = [c for c in calls if c in pressed or (self.params["mode"] == "NEW" and c in self.had_car)]
        self.held += len(calls) - len(taken)
        return taken

    def report(self):
        return [f"BATCHING {self.held}"]
