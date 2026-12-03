"""Watchdog (see engine/features/watchdog.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

LIMITS = range(8, 25)
COUNTS = ("ROW", "TOTAL")


def count_text(count: str) -> str:
    if count == "ROW":
        return ("In the run step of every tick, every process that is `BLOCKED` at that moment adds 1 to its watchdog "
                "count, and every other process that has not terminated sets its count to 0. So the count of a "
                "`BLOCKED` process is the number of run steps in a row, up to then, in which it was `BLOCKED`.")
    return ("In the run step of every tick, every process that is `BLOCKED` at that moment adds 1 to its watchdog "
            "count. Nothing else changes the count: it is the number of run steps in which the process was `BLOCKED` "
            "since it was created, in all, also when it ran or waited in the ready queue in between.")


def count_summary(count: str) -> str:
    if count == "TOTAL":
        return ("The watchdog count of a process now counts every run step in which it was blocked since it was "
                "created, instead of only those in a row")
    return ("The watchdog count of a process now counts only the run steps in a row in which it was blocked, instead "
            "of all of them since it was created")


def before_text(spec) -> str:
    """The sentence on what the watchdog comes before at the start of a tick, or ''."""
    later = (["the refill of credits"] if spec.has("credit") else []) + (
        ["the kills of the CPU time limit"] if spec.has("cpulimit") and spec.param("cpulimit", "check") == "BEFORE"
        else []) + (["the kills for out of memory"] if spec.has("oom") else []) + (
        ["the breaking of deadlocks"] if spec.has("deadlock") else [])
    if not later:
        return ""
    listed = ", ".join(later[:-1]) + " and " + later[-1] if len(later) > 1 else later[0]
    return f" This comes before {listed}."


class WatchdogDef(FeatureDef):
    NAME = "watchdog"
    TITLE = "Watchdog"
    ADDED = "A watchdog now kills the processes that stay blocked too long"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(10, 16), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"] and abs(v - p["limit"]) <= 2])
        count = "TOTAL" if p["count"] == "ROW" else "ROW"
        return [ParamChange("limit", limit, f"The watchdog now kills a blocked process when its watchdog count "
                                            f"reaches {limit} instead of {p['limit']}"),
                ParamChange("count", count, count_summary(count))]

    def section(self, spec, p):
        limit = p["limit"]
        row = p["count"] == "ROW"
        others = ([("STOPPED", "Stopping and continuing")] if spec.has("stop") else []) + (
            [("MEMWAIT", "Memory")] if spec.has("memory") else []) + (
            [("HELD", "Process limit")] if spec.has("maxprocs") else [])
        states = []
        if spec.has("stop"):
            states.append("A stopped process that is `BLOCKED` counts as every `BLOCKED` process, and it can be "
                          "killed by the watchdog (see Stopping and continuing).")
        if spec.has("swap"):
            states.append("A swapped-out process is `BLOCKED` until its wait ends (see Swapping).")
        if others:
            names = [f"`{s}`" for s, _ in others]
            listed = ", ".join(names[:-1]) + " or " + names[-1] if len(names) > 1 else names[0]
            effect = "its count goes back to 0 in the run step" if row else "its count does not grow"
            states.append(f"A process in the state {listed} is not `BLOCKED`, so that {effect}, and the watchdog "
                          "never kills it.")
        kill = spec.params("kill")
        if kill and kill["blocked"] == "ON_WAKE":
            states.append("A pending kill does not change this: a `BLOCKED` process whose kill is pending is killed "
                          "by the watchdog as above, with its `WATCHDOG` event, and its pending kill ends with it (see "
                          "Killing).")
        example = ("For example, a process that blocks in the completion step of tick b and stays `BLOCKED` has the "
                   f"count {limit} at the start of tick b + {limit}, and it is killed then, before the wakeups step of "
                   "that tick could end its wait." if row else
                   "For example, a process with the count c below "
                   f"{limit} that blocks in the completion step of tick b and stays `BLOCKED` has the count {limit} "
                   f"at the start of tick b + {limit} − c, and it is killed then, before the wakeups step of that tick "
                   "could end its wait.")
        return "\n\n".join([
            "Every process has a watchdog count, a number of run steps, which is 0 when the process is created. "
            + count_text(p["count"]) + " A terminated process keeps the count it had when it terminated. The count "
            "is the same for every reason of the `BLOCK` event of the process.",
            f"At the start of every tick t, before step 1 (see Ticks), the watchdog kills every process that is "
            f"`BLOCKED` and whose watchdog count is {limit} or more. It takes these processes one after another, in "
            "the order in which they blocked: the process whose latest `BLOCK` event was written first comes first. "
            "For each one, the simulator writes `WATCHDOG <process>`, then `KILLED <process>`, and the process leaves "
            "its wait and enters the state `KILLED`. Its finish tick is t. The clean-up of its termination follows "
            "at once (see Termination), before the next process is taken. A process that is no longer `BLOCKED` "
            "when its turn comes, because the clean-up of an earlier kill ended its wait or killed it, is skipped. "
            + example,
        ] + ([" ".join(states)] if states else []))

    def events(self, spec, p):
        return [Event("WATCHDOG", "process", "The process was blocked too long, and is killed next."),
                Event("KILLED", "process", "The process was killed.")]

    def states(self, spec, p):
        return [("KILLED", "it was killed")]

    def step_notes(self, spec, p):
        return {"START": ["At every tick, before step 1, the watchdog kills the processes that have been `BLOCKED` "
                          f"too long (see Watchdog).{before_text(spec)}"],
                "RUN": ["In this step, the watchdog counts change by the states of the processes (see Watchdog)."]}

    def proc_fields(self, spec, p):
        return ["watched is the watchdog count of the process at the end (see Watchdog)"]

    def shape_program(self, gen, p, prog, focus):
        """In focus, an I instruction about as long as the limit, so that the watchdog sometimes kills."""
        if focus and gen.chance(0.6):
            ticks = max(1, p["limit"] + gen.rnd.randint(-2, 0))
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), f"I{ticks}")
        return prog
