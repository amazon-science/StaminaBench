"""Trylock (see engine/features/trylock.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.mutex import MutexDef

FAILS = ("GO_ON", "YIELD")
SLICES = ("NEW", "KEEP")
FAIL_VERBS = {"GO_ON": ("goes on at once", "going on at once"), "YIELD": ("gives up its CPU", "giving up its CPU")}


def keeps(spec, p) -> bool:
    return spec.sliced() and p["fail"] == "YIELD" and p["slice"] == "KEEP"


class TrylockDef(FeatureDef):
    NAME = "trylock"
    TITLE = "Trylock"
    REQUIRES = ("mutex",)
    ADDED = "Processes can now try to lock a mutex without waiting for it, with the new instruction J"

    def sample_params(self, spec, rnd):
        return {"fail": rnd.choice(FAILS), "slice": rnd.choice(SLICES)}

    def param_changes(self, spec, p, rnd):
        fail = "YIELD" if p["fail"] == "GO_ON" else "GO_ON"
        out = [ParamChange("fail", fail, f"A process whose J instruction fails now {FAIL_VERBS[fail][0]}, instead "
                                         f"of {FAIL_VERBS[p['fail']][1]}")]
        if spec.sliced() and p["fail"] == "YIELD":
            if p["slice"] == "NEW":
                out.append(ParamChange("slice", "KEEP", "A process that gives up its CPU after a failed J instruction "
                                                        "now keeps its time slice"))
            else:
                out.append(ParamChange("slice", "NEW", "A process that gives up its CPU after a failed J instruction "
                                                       "now starts a new time slice when it is next dispatched"))
        return out

    def section(self, spec, p):
        if p["fail"] == "GO_ON":
            fail = "the process goes on at once with the C instruction after the J instruction."
        else:
            fail = ("the process gives up its CPU: it leaves its CPU and enters the ready queue, without blocking. It "
                    "goes on with the C instruction after the J instruction when it is next dispatched, which can "
                    "happen in the dispatch step of the same tick, also on another CPU (see Ticks).")
            if keeps(spec, p):
                fail += (" It keeps its time slice (see Scheduling policy). It does not expire in the completion "
                         "step in which it gives up its CPU, even when it has run a whole time slice, because only a "
                         "process that is still on its CPU expires (see Ticks); when it is next dispatched, it runs "
                         "at least one tick before the next completion step can find that it has run a whole time "
                         "slice.")
            elif spec.sliced():
                fail += " It starts a new time slice when it is next dispatched."
        return ("A J instruction tries to lock a mutex without waiting for it. When a process takes the instruction "
                "`J<m>` and mutex m is free, the process takes m as with an L instruction: the simulator writes "
                "`LOCK <process> <m>`, the process holds m, and it goes on. A mutex that a process took this way is "
                "held as one that it took with an L instruction, for every rule of this specification.\n\n"
                "When another process holds m, the J instruction fails: the simulator writes `TRYFAIL <process> "
                f"<m>`, the process does not take m, and {fail}\n\n"
                "A J instruction never makes the process wait for m: the process never joins the wait queue of m, "
                "and it never blocks on a J instruction.")

    def workload_notes(self, spec, p):
        return [f"In the instruction `J<m>`, m is a mutex number from 1 to {COUNT}. A process never reaches `J<m>` "
                "while it holds mutex m."]

    def events(self, spec, p):
        return [Event("TRYFAIL", "process, mutex", "The J instruction of the process failed, because another "
                                                   "process holds the mutex.")]

    def instructions(self, spec, p):
        if p["fail"] == "GO_ON":
            return ["`J<m>`: try to lock mutex m. The process takes m when m is free, and it does not take it when "
                    "another process holds it; in both cases it goes on (see Trylock)."]
        return ["`J<m>`: try to lock mutex m. The process takes m when m is free, and goes on. When another process "
                "holds m, the process does not take it, and it gives up its CPU without blocking; then it goes on "
                "with the C instruction after the J instruction when it is next dispatched (see Trylock)."]

    def ready_entries(self, spec, p):
        return ["when it gives up its CPU after a failed J instruction"] if p["fail"] == "YIELD" else []

    def slice_keepers(self, spec, p):
        return ["a process that gave up its CPU after a failed J instruction (see Trylock)"] if keeps(spec, p) else []

    def shape_program(self, gen, p, prog, focus):
        """J<m> for a mutex that the program does not lock yet, and usually U<m> after it. In focus, the program
        sometimes also locks another mutex with L, so that J instructions meet held mutexes."""
        if focus and gen.chance(0.4):
            prog = MutexDef().shape_program(gen, {}, prog, False)
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.45):
                continue
            used = {int(op[1:]) for op in prog if op[0] in "LJ"}
            free = [m for m in range(1, COUNT + 1) if m not in used]
            if not free:
                break
            m = gen.rnd.choice(free)
            i = gen.rnd.choice(gen.c_positions(prog))
            prog = gen.insert(prog, i, f"J{m}")
            if gen.chance(0.85):
                j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
                prog = gen.insert(prog, j, f"U{m}")
        return prog
