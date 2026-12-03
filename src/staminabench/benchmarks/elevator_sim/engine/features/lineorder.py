"""Lineorder: the passengers who try to board an open car do so by the length of their trips, shortest first (NEAR)
or longest first (FAR), or the last to begin to wait first (LAST); VIP passengers first still go first."""

from ..core_names import DOWN, UP
from ..feature import Feature


class Lineorder(Feature):
    NAME = "lineorder"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.overtakes = 0

    def key(self, p):
        vip = self.sim.feature("vip")
        group = 0 if vip is not None and vip.params["mode"] == "FIRST" and p in vip.vips else 1
        trip = abs(p.dest - p.floor)
        order = self.params["order"]
        if order == "NEAR":
            return (group, trip, p.wno)
        if order == "FAR":
            return (group, -trip, p.wno)
        return (group, -p.wno)

    def board_order(self, passengers, car):
        return sorted(passengers, key=self.key)

    def on_board(self, p, car):
        direction = UP if p.dest > car.floor else DOWN
        self.overtakes += sum(1 for q in self.sim.hall[car.floor] if q.direction() == direction and q.wno < p.wno)

    def report(self):
        return [f"OVERTAKES {self.overtakes}"]
