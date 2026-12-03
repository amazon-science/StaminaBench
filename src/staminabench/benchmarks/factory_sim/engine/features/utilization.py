"""Utilization: a report line per machine with the run steps it spent in each machine state: busy, the states of the
features that are on (setup, down, maintenance, break, warmup, blocked) and idle, in ticks or in percent."""

from ..feature import Feature


class Utilization(Feature):
    NAME = "utilization"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.states = states(sim)
        self.ticks = {m: {s: 0 for s in self.states} for m in sim.machines}
        self.now = {}  # machine -> its state in the run step of this tick, set right before the run step
        self.busy_before = {}  # machine -> its busy time before the run step of this tick

    def state(self, machine):
        """The first state of the list that applies to `machine` in the coming run step, in the order in which the
        run step asks the features whether they keep the job from being processed (registry order)."""
        sim, job = self.sim, machine.job
        setups, breakdowns = sim.feature("setups"), sim.feature("breakdowns")
        maintenance, shifts = sim.feature("maintenance"), sim.feature("shifts")
        warmup, buffers = sim.feature("warmup"), sim.feature("buffers")
        pause = sim.feature("pause")
        if job is not None and setups is not None and setups.in_setup(machine):
            return "SETUP"
        if breakdowns is not None and machine in breakdowns.down:
            return "DOWN"
        if maintenance is not None and machine in maintenance.until:
            return "MAINT"
        if job is not None and shifts is not None and shifts.skips_tick(job, machine):  # shifts.skips_tick is pure
            return "BREAK"
        if job is not None and warmup is not None and warmup.left.get(machine, 0) > 0:
            return "WARMUP"
        if job is not None and pause is not None and pause.skips_tick(job, machine):  # pause.skips_tick is pure
            return "PAUSED"
        if buffers is not None and machine in buffers.held:
            return "BLOCKED"
        return "IDLE" if job is None else "BUSY"

    def on_step(self, step):
        if step == "DISPATCH":
            for m in self.sim.machines:
                self.now[m] = self.state(m)
                self.busy_before[m] = m.busy
        elif step == "RUN":
            for m in self.sim.machines:
                state = self.now[m]
                assert (state == "BUSY") == (m.busy > self.busy_before[m]), (m.name, state)
                self.ticks[m][state] += 1

    def report(self):
        total = self.sim.t
        lines = []
        for m in self.sim.machines:
            values = [self.ticks[m][s] for s in self.states]
            if self.params["unit"] == "PERCENT":
                values = [100 * v // total if total else 0 for v in values]
            lines.append(" ".join(str(x) for x in ["UTIL", m.name] + values))
        return lines


def states(sim):
    """The machine states of the spec, in the order of the fields of the UTIL line."""
    spec = sim.spec
    stopping = ("shifts", "pause")  # features whose state is a machine state only in their mode STOP
    optional = [("setups", "SETUP"), ("breakdowns", "DOWN"), ("maintenance", "MAINT"),
                ("shifts", "BREAK"), ("warmup", "WARMUP"), ("pause", "PAUSED"), ("buffers", "BLOCKED")]
    names = [state for feature, state in optional if feature in spec["features"]
             and (feature not in stopping or spec["features"][feature]["mode"] == "STOP")]
    return ["BUSY"] + names + ["IDLE"]
