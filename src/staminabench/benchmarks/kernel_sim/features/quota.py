"""CPU quotas (see engine/features/quota.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.quota import GROUPS
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

PERIODS = (6, 8, 10)
MIN_PERIOD, MAX_PERIOD = 4, 12


class QuotaDef(FeatureDef):
    NAME = "quota"
    TITLE = "CPU quotas"
    ADDED = (f"Processes can now be in {GROUPS} groups, by the new SPAWN key `group`, and each group may run only so "
             "many CPU ticks per period")

    def ready_exits(self, spec, p):
        return ["when it is throttled"]

    def sample_params(self, spec, rnd):
        period = rnd.choice(PERIODS)
        budgets = tuple(rnd.randint(2, period // 2 + 1) for _ in range(GROUPS))
        return {"period": period, "budgets": budgets}

    def param_changes(self, spec, p, rnd):
        period = p["period"]
        changes = []
        periods = [v for v in (period - 2, period + 2) if MIN_PERIOD <= v <= MAX_PERIOD and v > max(p["budgets"])]
        if periods:
            new = rnd.choice(periods)
            changes.append(ParamChange("period", new, f"A quota period now lasts {new} ticks instead of {period}"))
        for g in range(1, GROUPS + 1):
            old = p["budgets"][g - 1]
            new = rnd.choice([b for b in range(1, period) if b != old and abs(b - old) <= 2])
            budgets = tuple(new if k == g - 1 else b for k, b in enumerate(p["budgets"]))
            word = "tick" if new == 1 else "ticks"
            changes.append(ParamChange("budgets", budgets, f"Group {g} now has a budget of {new} CPU {word} per "
                                                           f"period instead of {old}"))
        return changes

    def section(self, spec, p):
        period = p["period"]
        child = (" A child that an F instruction creates is in the group of the process that created it, or in no "
                 "group when that process is in none." if spec.has("fork") else "")
        budgets = ", and ".join(f"group {g} has a budget of {b}" for g, b in enumerate(p["budgets"], 1))
        return "\n\n".join([
            f"There are {GROUPS} groups of processes, numbered from 1 to {GROUPS}. The key `group=<g>` of a SPAWN "
            "command puts its process in group g. A process that a SPAWN command without `group` creates is in no "
            f"group.{child} A process stays in its group until it terminates. A process in no group is never "
            "throttled, and the rest of this section does not apply to it.",
            f"Time is divided into periods of {period} ticks: period k is made of the ticks from k × {period} to "
            f"k × {period} + {period - 1}. Each group has a budget of CPU ticks per period: {budgets}. The use of a "
            "group is the number of ticks that its processes have run in the run steps of the current period, "
            "counted over all its processes and CPUs. At the start of every tick that is a multiple of "
            f"{period}, before the completion step, the use of every group goes back to 0. A group has used up "
            "its budget when its use is at least its budget.",
            "Right before the dispatch step of every tick t, after the wakeups and commands steps, the processes "
            "of the groups that have used up their budget are throttled. The processes of all such groups are "
            "taken together: first all the `RUNNING` ones, in ascending order of their CPU, then all the `READY` "
            "ones, in queue order. A throttled process blocks: the simulator "
            "writes `BLOCK <process> QUOTA`, and the process leaves its CPU or the ready queue. Its wait ends at "
            f"the first tick after t that is a multiple of {period}. A process that was throttled while it ran "
            "goes on with the rest of its current C instruction when it next runs. Processes in other states are "
            "not throttled.",
        ])

    def spawn_keys(self, spec, p):
        return [("group=<group>", f"In `group=<group>`, the group is a number from 1 to {GROUPS}.")]

    def block_reasons(self, spec, p):
        return [("QUOTA", "a throttle of its group (see CPU quotas)")]

    def step_notes(self, spec, p):
        later = "COMMANDS" if spec.wake_first else "WAKE"
        return {later: ["At the end of this step, after everything else in it, the processes of the groups that "
                        "have used up their budget are throttled (see CPU quotas)."]}

    def report_lines(self, spec, p):
        return ["A line per group, in ascending order: `GROUP <g> <cpu> <throttles>`, where cpu is the number of "
                "ticks that the processes of the group ran over the whole run, and throttles is the number of "
                "`BLOCK <process> QUOTA` events of its processes."]

    def spawn_fields(self, gen, p, name, focus):
        if not gen.chance(0.9 if focus else 0.6):
            return []
        g = 1 if gen.chance(0.5) else 2
        return [f"group={g}"]
