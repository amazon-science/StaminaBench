"""Respawning: the SPAWN key respawn=<n>. When such a process exits, its SPAWN command is made again `delay` ticks
later, at the end of the commands step, with the name <name>_<k> and n − 1 respawns."""

from ..core_names import EXITED
from ..feature import Feature


class Respawn(Feature):
    NAME = "respawn"
    SPAWN_KEYS = ("respawn",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.left = {}  # proc -> its respawns
        self.origin = {}  # proc -> the fields of the SPAWN command of the workload file that began its series
        self.made = {}  # name of that SPAWN command -> number of respawns created so far
        self.due = []  # (tick, origin, respawns) of the respawns to create, in the order in which their processes exited
        self.making = None  # the origin of the respawn being created

    def on_spawn(self, proc, fields):
        if "respawn" in fields:
            self.left[proc] = int(fields["respawn"])
            self.origin[proc] = self.making or fields

    def on_terminate(self, proc):
        if proc.state == EXITED and self.left.get(proc, 0) > 0:
            self.due.append((self.sim.t + self.params["delay"], self.origin[proc], self.left[proc] - 1))

    def on_step(self, step):
        if step != "COMMANDS":
            return
        t = self.sim.t
        for item in [d for d in self.due if d[0] == t]:
            self.due.remove(item)
            _, origin, left = item
            k = self.made.get(origin["name"], 0) + 1
            self.made[origin["name"]] = k
            fields = dict(origin, at=str(t), name=f"{origin['name']}_{k}", respawn=str(left))
            if "deadline" in origin:  # the deadline keeps its distance from the creation tick
                fields["deadline"] = str(t + int(origin["deadline"]) - int(origin["at"]))
            self.making = origin
            self.sim.spawn(fields)
            self.making = None

    def on_enter_ready(self, proc, how):
        if self.making is not None and how == "ARRIVE" and self.params["queue"] == "HEAD":
            self.sim.ready.remove(proc)
            self.sim.ready.insert(0, proc)

    def busy(self):
        return bool(self.due)
