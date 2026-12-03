"""VIP: passengers with the CALL key `vip` go first (FIRST), or make their car stop only for its riders (EXPRESS)."""

from ..feature import Feature


class Vip(Feature):
    NAME = "vip"
    CALL_KEYS = ("vip",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.vips = set()

    def on_call(self, p, fields):
        if "vip" in fields:
            self.vips.add(p)

    def holds_vip(self, floor, direction):
        return any(p in self.vips and p.direction() == direction and self.sim.in_call(p)
                   for p in self.sim.hall[floor])

    def call_order(self, calls):
        if self.params["mode"] != "FIRST":
            return calls
        first = [c for c in calls if self.holds_vip(*c)]
        return first + [c for c in calls if c not in first]

    def board_order(self, passengers, car):
        if self.params["mode"] != "FIRST":
            return passengers
        return [p for p in passengers if p in self.vips] + [p for p in passengers if p not in self.vips]

    def passes(self, car):
        if self.params["mode"] != "EXPRESS" or not any(p in self.vips for p in car.riders):
            return False
        if any(p.dest == car.floor for p in car.riders):
            return False
        service = self.sim.feature("service")
        return service is None or car not in service.forced  # a car going out of service stops anyway

    def report(self):
        vips = [p for p in self.sim.passengers if p in self.vips]
        return [f"VIP {len(vips)} {sum(p.wait for p in vips)} {sum(p.ride for p in vips)}"]
