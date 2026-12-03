"""Compaction: when no hole is large enough for a process but the free units are enough, the blocks move together,
to the lowest or to the highest addresses, so that the free units form one hole."""

from ..feature import Feature


class Compaction(Feature):
    NAME = "compaction"

    def make_room(self, proc):
        memory = self.sim.feature("memory")
        free = memory.params["size"] - sum(units for _, units in memory.held.values())
        if free < memory.need[proc]:
            return False
        self.sim.emit("COMPACT", proc.name)
        at = 0 if self.params["direction"] == "DOWN" else free
        for owner, (address, units) in sorted(memory.held.items(), key=lambda item: item[1][0]):
            if address != at:
                memory.held[owner] = (at, units)
                self.sim.emit("MOVE", owner.name, at)
            at += units
        return True
