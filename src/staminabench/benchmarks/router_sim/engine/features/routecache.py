"""Route cache: the forwarding step keeps the routes that it found for the last few destination addresses, and a
packet whose destination is cached takes the cached route; by parameters, route changes empty the cache, and a miss
costs the step one more packet."""

from ..core_names import address_text
from ..feature import Feature


class Routecache(Feature):
    NAME = "routecache"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.cache = []  # [destination, route], the most recently used first
        self.hits = 0
        self.misses = 0

    def take_route(self, packet, route):
        sim = self.sim
        entry = next((e for e in self.cache if e[0] == packet.dst), None)
        if entry is not None and all(f.usable_route(entry[1], packet) for f in sim.features):
            self.hits += 1
            self.cache.remove(entry)
            self.cache.insert(0, entry)
            return entry[1]
        self.misses += 1
        if entry is not None:
            self.cache.remove(entry)
        if route is not None:
            self.cache.insert(0, [packet.dst, route])
            del self.cache[self.params["size"]:]
        if self.params["cost"] == "SLOT":
            sim.slots = max(0, sim.slots - 1)
        return route

    def on_route(self, route, fields):
        if self.params["flush"] == "FLUSH":
            self.cache = []

    def report(self):
        return ([f"CACHE {self.hits} {self.misses}"]
                + [f"CACHED {address_text(dst)} {route.text()}" for dst, route in self.cache])
