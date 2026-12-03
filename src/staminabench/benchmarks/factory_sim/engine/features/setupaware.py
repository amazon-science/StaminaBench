"""Setup-aware dispatch: a job prefers an idle machine whose family is its own family."""

from ..feature import Feature

# The tier of a machine for a job: the job starts on a machine of the best tier there is; tier OTHER leaves the
# choice to the features after this one and to the core.
MATCH, NEXT, OTHER = 0, 1, 2
BLANK_TIER = {"MATCH": MATCH, "NEXT": NEXT, "OTHER": OTHER}  # the tier of a machine without a family, by parameter


class Setupaware(Feature):
    NAME = "setupaware"

    def tier(self, job, machine):
        setups = self.sim.feature("setups")
        family = setups.machine_family.get(machine)
        if family is None:
            return BLANK_TIER[self.params["blank"]]
        return MATCH if family == setups.family_of(job) else OTHER

    def pick_machine(self, job, machines):
        best = min(self.tier(job, m) for m in machines)
        if best == OTHER:
            return None
        chosen = [m for m in machines if self.tier(job, m) == best]
        if self.sim.spec["machine_pick"] == "IDLE":
            return min(chosen, key=lambda m: (m.idle_since, m.index))
        return chosen[0]
