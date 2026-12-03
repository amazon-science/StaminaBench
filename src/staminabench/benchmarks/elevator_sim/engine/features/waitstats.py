"""Wait statistics: per floor (or per floor and direction), the waits that began there, the boardings that ended
them and their lengths."""

from ..core_names import DOWN, UP
from ..feature import Feature


class Waitstats(Feature):
    NAME = "waitstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.current = {}  # passenger -> (floor, direction, tick of its CALL event) of the wait it is in
        self.calls = {}  # (floor, direction) -> waits that began there
        self.lengths = {}  # (floor, direction) -> lengths of the waits there that ended with a BOARD event

    def on_call_event(self, p):
        key = (p.floor, p.direction())
        self.current[p] = key + (self.sim.t,)
        self.calls[key] = self.calls.get(key, 0) + 1

    def on_board(self, p, car):
        floor, direction, tick = self.current.pop(p)
        self.lengths.setdefault((floor, direction), []).append(self.sim.t - tick)

    def groups(self):
        """(fields that name the line, the keys whose waits it counts), in report order."""
        top = self.sim.n_floors - 1
        if self.params["by"] == "FLOOR":
            return [((f,), [(f, UP), (f, DOWN)]) for f in range(top + 1)]
        return [((f, d), [(f, d)]) for f in range(top + 1) for d in (UP, DOWN)
                if not (d == UP and f == top) and not (d == DOWN and f == 0)]

    def report(self):
        lines = []
        for head, keys in self.groups():
            calls = sum(self.calls.get(k, 0) for k in keys)
            if calls == 0 and self.params["floors"] == "USED":
                continue
            lengths = [n for k in keys for n in self.lengths.get(k, [])]
            fields = list(head) + [calls, len(lengths), sum(lengths), max(lengths, default=0)]
            lines.append(" ".join(str(x) for x in ["FLOOR"] + fields))
        return lines
