"""Accounting: every process belongs to a user (SPAWN key `user`, 0 without it), and the report sums up the
processes, CPU time, ready time and terminations of every user."""

from ..core_names import TERMINATED
from ..feature import Feature

USERS = 4  # users 0 to 3; SPAWN commands name users 1 to 3


class Accounting(Feature):
    NAME = "accounting"
    SPAWN_KEYS = ("user",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.user = {}  # proc -> its user

    def on_spawn(self, proc, fields):
        self.user[proc] = int(fields.get("user", 0))

    def on_create(self, proc, parent):
        if parent is not None:
            self.user[proc] = self.user[parent] if self.params["child"] == "PARENT" else 0

    def proc_fields(self, proc):
        return (self.user[proc],)

    def report(self):
        lines = []
        for u in range(USERS):
            procs = [p for p in self.sim.procs if self.user[p] == u]
            if not procs and self.params["empty"] == "HIDE":
                continue
            done = sum(1 for p in procs if p.state in TERMINATED)
            lines.append(f"USER {u} {len(procs)} {sum(p.cpu_time for p in procs)} "
                         f"{sum(p.ready_time for p in procs)} {done}")
        return lines
