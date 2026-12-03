"""Paging: the instruction T touches a page of the process; a page that is in no frame faults and blocks it."""

from ..feature import Feature

PAGES = 4


class Paging(Feature):
    NAME = "paging"
    INSTRUCTIONS = ("T",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        # (proc, page) -> [number of the touch that put it in its frame, number of its last touch]
        self.frames = {}
        self.touches = 0
        self.faults = {}  # proc -> number of faults

    def instruction(self, proc, op, arg):
        self.touches += 1
        page = (proc, arg)
        if page in self.frames:
            self.frames[page][1] = self.touches
            return False
        self.sim.emit("FAULT", proc.name, arg)
        self.faults[proc] = self.faults.get(proc, 0) + 1
        if len(self.frames) >= self.params["frames"]:
            which = 0 if self.params["replace"] == "FIFO" else 1
            victim = min(self.frames, key=lambda k: self.frames[k][which])
            del self.frames[victim]
            self.sim.emit("EVICT", victim[0].name, victim[1])
        self.frames[page] = [self.touches, self.touches]
        self.sim.block_until(proc, "PAGE", self.sim.t + self.params["fault"])
        return True

    def on_terminate(self, proc):
        self.frames = {k: v for k, v in self.frames.items() if k[0] is not proc}

    def proc_fields(self, proc):
        return (self.faults.get(proc, 0),)
