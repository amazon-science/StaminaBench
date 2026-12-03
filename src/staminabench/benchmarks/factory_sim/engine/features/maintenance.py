"""Maintenance: a machine that has had `every` starts since its last maintenance is maintained for `ticks` ticks
once it holds no job, at the start of the dispatch step."""

from ..feature import Feature


class Maintenance(Feature):
    NAME = "maintenance"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {m: 0 for m in sim.machines}  # starts since the last maintenance
        self.until = {}  # machine in maintenance -> the tick at which its maintenance ends
        self.done = {m: 0 for m in sim.machines}  # MAINT_START events

    def on_start(self, job, machine):
        self.count[machine] += 1

    def on_step(self, step):
        if step != "PRE_DISPATCH":
            return
        t = self.sim.t
        for machine in self.sim.machines:
            if self.until.get(machine) == t:
                del self.until[machine]
                self.sim.emit("MAINT_END", machine.name)
                machine.idle_since = t  # for the IDLE machine choice, it is idle since its maintenance ended
        for machine in self.sim.machines:
            if machine.job is None and machine not in self.until and self.count[machine] >= self.params["every"]:
                self.begin(machine)

    def begin(self, machine):
        self.sim.emit("MAINT_START", machine.name)
        self.count[machine] = 0
        self.done[machine] += 1
        self.until[machine] = self.sim.t + self.params["ticks"]
        setups = self.sim.feature("setups")
        if setups is not None and self.params["clear"]:
            setups.machine_family.pop(machine, None)

    def machine_usable(self, machine):
        return machine not in self.until

    def report(self):
        return [f"MAINTENANCE {m.name} {self.count[m]} {self.done[m]}" for m in self.sim.machines]
