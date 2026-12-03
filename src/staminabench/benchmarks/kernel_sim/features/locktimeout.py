"""Lock timeouts (see engine/features/locktimeout.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.mutex import MutexDef

MIN_TIMEOUT, MAX_TIMEOUT = 3, 8


class LocktimeoutDef(FeatureDef):
    NAME = "locktimeout"
    TITLE = "Lock timeouts"
    REQUIRES = ("mutex",)
    ADDED = "A process that blocks on an L instruction now waits for the mutex for a limited number of ticks"

    def sample_params(self, spec, rnd):
        return {"timeout": rnd.randint(MIN_TIMEOUT, MAX_TIMEOUT)}

    def param_changes(self, spec, p, rnd):
        timeout = rnd.choice([v for v in range(MIN_TIMEOUT, MAX_TIMEOUT + 1)
                              if v != p["timeout"] and abs(v - p["timeout"]) <= 3])
        return [ParamChange("timeout", timeout, f"A process that blocks on an L instruction now waits at most "
                                                f"{timeout} ticks for the mutex instead of {p['timeout']}")]

    def section(self, spec, p):
        t = p["timeout"]
        kill = spec.params("kill")
        instead = " or ".join(w for w, on in (("killed", kill and kill["blocked"] == "ON_WAKE"),
                                              ("stopped", spec.has("stop"))) if on)
        wake_rules = (f" The simulator writes `TIMEOUT` also when the process is then {instead} instead of waking "
                      "(see Processes)." if instead else "")
        condvar = ("\n\nOnly a wait that began with an L instruction can time out. A process that joins the wait "
                   "queue of mutex c to take it again after it left the wait queue of condition variable c (see "
                   "Condition variables) does not time out, however long it waits." if spec.has("condvar") else "")
        others = [f"for {what} (see {title})" for what, title, on in (
            ("priority inheritance", "Priority inheritance", spec.has("inherit")),
            ("deadlocks", "Deadlock detection", spec.has("deadlock"))) if on]
        after = (" From the moment it leaves the wait queue, the process no longer waits for m, also "
                 + " and ".join(others) + "." if others else "")
        return (f"A process that blocks on an L instruction waits for the mutex for at most {t} ticks. Let m be the "
                "mutex and b the tick of the completion step in which the process took the L instruction. In the "
                f"wakeup step of tick b + {t}, when the waits for mutexes time out (see Ticks), a process that is "
                "still in the wait queue of m at that point times out: the simulator writes `TIMEOUT <process> "
                "<m>`, the process leaves the wait queue of m, "
                f"and its wait ends, so that it wakes (see Processes).{wake_rules} The processes that time out at "
                "the same tick do so one after another, in the order in which they blocked.\n\n"
                "A process that times out does not hold m. When it next runs, it goes on with the C instruction "
                "after the L instruction, as after any wait. A process that takes m before it times out, or that "
                f"terminates, does not time out.{after}{condvar}")

    def events(self, spec, p):
        return [Event("TIMEOUT", "process, mutex", "The wait of the process for the mutex timed out.")]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the waits for mutexes that time out at tick t time out (see Lock timeouts)."]}

    def proc_fields(self, spec, p):
        return ["timeouts is the number of times the process timed out while it waited for a mutex (see Lock "
                "timeouts)"]

    def shape_program(self, gen, p, prog, focus):
        """In focus, more programs lock mutexes, so that processes wait for them long enough to time out."""
        if not focus:
            return prog
        return MutexDef().shape_program(gen, {}, prog, True)
