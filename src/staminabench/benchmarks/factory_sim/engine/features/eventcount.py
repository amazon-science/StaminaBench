"""Event counts: report lines `EVENTS <name> <count>`, one per event name of the event log, with the number of its
event lines (measure LINES) or of the different ticks with at least one of them (TICKS), in the order of the names
(order NAME), of their first appearance in the log (FIRST), or by count, the largest first, ties by name (COUNT)."""

from ..feature import Feature


class Eventcount(Feature):
    NAME = "eventcount"

    def report(self):
        lines, ticks, first = {}, {}, {}  # name -> event lines, ticks with one, index of its first line
        for n, event in enumerate(self.sim.events):
            tick, name = event.split(" ")[:2]
            lines[name] = lines.get(name, 0) + 1
            ticks.setdefault(name, set()).add(tick)
            first.setdefault(name, n)
        count = lines if self.params["measure"] == "LINES" else {name: len(t) for name, t in ticks.items()}
        order = self.params["order"]
        if order == "NAME":
            names = sorted(count)
        elif order == "FIRST":
            names = sorted(count, key=first.get)
        else:
            names = sorted(count, key=lambda name: (-count[name], name))
        return [f"EVENTS {name} {count[name]}" for name in names]
