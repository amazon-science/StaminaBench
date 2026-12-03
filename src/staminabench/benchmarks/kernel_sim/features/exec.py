"""Exec (see engine/features/exec.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT as MUTEXES
from staminabench.benchmarks.kernel_sim.engine.features.rwlock import COUNT as RWLOCKS
from staminabench.benchmarks.kernel_sim.engine.features.spinlock import COUNT as SPINLOCKS
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

REQUEUES = ("STAY", "TAIL")
# The instructions that take a lock, which programs never reach while they hold it: EXEC programs have none of them.
TAKERS = (("mutex", ("L",)), ("trylock", ("J",)), ("spinlock", ("O",)), ("rwlock", ("Q", "E")))
# The instructions that release a lock, which an EXEC program may hold: (feature, letter, number of locks).
RELEASES = (("mutex", "U", MUTEXES), ("spinlock", "Z", SPINLOCKS), ("rwlock", "X", RWLOCKS))
# What a process can hold, by feature.
HELD = (("mutex", "the mutexes"), ("semaphore", "the units of semaphores"), ("rwlock", "the read-write locks"),
        ("spinlock", "the spin locks"), ("memory", "its block of memory"))


def requeue_summary(requeue: str) -> str:
    if requeue == "TAIL":
        return ("An EXEC command now moves a running or ready process to the tail of the ready queue, instead of "
                "leaving it where it is")
    return ("An EXEC command now leaves a running or ready process where it is, instead of moving it to the tail of "
            "the ready queue")


def takers(spec):
    return [f"`{op}`" for name, ops in TAKERS if spec.has(name) for op in ops]


class ExecDef(FeatureDef):
    NAME = "exec"
    TITLE = "Exec"
    ADDED = "Workload files can now give a process a new program with the new command EXEC"

    def sample_params(self, spec, rnd):
        return {"requeue": rnd.choice(REQUEUES)}

    def param_changes(self, spec, p, rnd):
        requeue = "TAIL" if p["requeue"] == "STAY" else "STAY"
        return [ParamChange("requeue", requeue, requeue_summary(requeue))]

    def section(self, spec, p):
        sliced = spec.sliced()
        if p["requeue"] == "STAY":
            running = ("- `RUNNING`: it stays on its CPU" + (", in the same time slice, with the ticks it has run in "
                                                             "it," if sliced else ",")
                       + " and it runs its new current C instruction from the run step of this tick on.")
            ready = "- `READY`: it keeps its place in the ready queue."
        else:
            running = ("- `RUNNING`: it leaves its CPU and enters the ready queue at its tail, and the simulator "
                       "writes no other event for that. "
                       + ("It starts a new time slice when it is next dispatched, which can happen in the dispatch "
                          "step of this tick." if sliced else "It can be dispatched again in the dispatch step of "
                                                              "this tick."))
            ready = ("- `READY`: it leaves the ready queue and enters it again at its tail, and the simulator writes "
                     "no other event for that." + (" A process that is to keep its time slice keeps it."
                                                   if sliced else ""))
        others = (["`STOPPED`"] if spec.has("stop") else []) + (["`MEMWAIT`"] if spec.has("memory") else []) + (
            ["`HELD`"] if spec.has("maxprocs") else [])
        states = [running, ready,
                  "- `BLOCKED`: it stays blocked, and its wait goes on. When its wait ends, it goes on with its new "
                  "current C instruction."]
        if others:
            listed = ", ".join(others[:-1]) + " or " + others[-1] if len(others) > 1 else others[0]
            states.append(f"- {listed}: it stays in that state, and it goes on with its new current C instruction "
                          "when it next runs.")
        notes = []
        if spec.has("spinlock"):
            notes.append("A spinner stays a spinner of its spin lock s, in whatever state it is, and it takes s, "
                         "spins or blocks on s as before (see Spin locks); the current C instruction that it runs "
                         "once it takes s is the first C instruction of the new program.")
        if spec.has("vfork") and spec.param("vfork", "until") == "FIRST":
            notes.append("When the parent of the process waits for it to end its first C instruction (see Blocking "
                         "fork) and the process has not ended that instruction yet, the first C instruction of the "
                         "new program takes its place: the wait ends when the process ends that new instruction.")
        left = [title for name, title in (("sjf", "Shortest job first"), ("hrrn", "Highest response ratio next"))
                if spec.has(name)]
        if left:
            notes.append("The ticks left of the current C instruction of the process (see " + " and ".join(left)
                         + ") are then all the ticks of the first C instruction of the new program.")
        if spec.has("signals"):
            notes.append("The handlers of the process stay in its list, and it runs them before its new current C "
                         "instruction (see Signals).")
        if spec.has("paging"):
            notes.append("The pages of the process that are in frames stay there (see Paging).")
        if spec.has("iocost"):
            notes.append("An exec cancels a reload that the process has not made yet (see I/O cost): the first C "
                         "instruction of the new program comes after no I instruction, so that the process does not "
                         "reload at its next dispatch, in whatever state the exec found it. The I instructions of "
                         "the new program lead to reloads as every I instruction does.")
        held = [phrase for name, phrase in HELD if spec.has(name)]
        holds = ("everything that it holds, such as " + (", ".join(held[:-1]) + " and " + held[-1] if len(held) > 1
                                                          else held[0])
                 + "; the new program can release what the process holds with its own instructions, and its "
                   "termination releases what it still holds then. ") if held else "everything that it holds. "
        return "\n\n".join([
            "An EXEC command gives the process of its name a new program. When no process of that name has been "
            "created, or the process has terminated, the simulator writes `EXEC_FAILED <name>`, and nothing else "
            "happens. Otherwise the simulator writes `EXEC <process>`, and the program of the command becomes the "
            "program of the process: the process drops its current C instruction, with the ticks of it that it has "
            "run, and the rest of its old program. Its current C instruction is now the first instruction of the new "
            "program, with none of it run, and from there on the process runs the new program as every process runs "
            "its program; when it ends the last C instruction of the new program, it exits. Every rule that says "
            "with which C instruction a process goes on, after a wait or when it is next dispatched, means its "
            "current C instruction, which is now the one of the new program.",
            "The exec changes nothing else about the process. It keeps its state, its priority, its parent and its "
            "children, its CPU time and every count that other sections give it, and " + holds
            + "By its state at the exec:\n\n" + "\n".join(states),
        ] + ([" ".join(notes)] if notes else []))

    def commands(self, spec, p):
        return ["`EXEC at=<tick> name=<name> prog=<program>` gives a process a new program (see Exec)."]

    def workload_notes(self, spec, p):
        letters = takers(spec)
        none = (" It has no " + (", ".join(letters[:-1]) + " or " + letters[-1] if len(letters) > 1 else letters[0])
                + " instruction.") if letters else ""
        return ["The name of an EXEC command can be any name, also one that no process has yet. The program of an "
                f"EXEC command is a program as described below.{none}"]

    def events(self, spec, p):
        return [Event("EXEC", "process", "An EXEC command gave the process a new program."),
                Event("EXEC_FAILED", "name", "An EXEC command named no process that has been created, or a process "
                                             "that has terminated.")]

    def ready_entries(self, spec, p):
        return ["when an EXEC command moves it to the tail (see Exec)"] if p["requeue"] == "TAIL" else []

    def ready_exits(self, spec, p):
        return ["when an EXEC command moves it to the tail"] if p["requeue"] == "TAIL" else []

    def proc_fields(self, spec, p):
        return ["execs is the number of `EXEC` events of the process (see Exec)"]

    def new_program(self, gen):
        """C (I C)* with short bursts, and sometimes a release of a lock or an F instruction."""
        prog = [gen.burst()]
        for _ in range(gen.rnd.randint(0, 2)):
            prog += [gen.io(), gen.burst()]
        for name, op, count in RELEASES:
            if gen.spec.has(name) and gen.chance(0.4):
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), f"{op}{gen.rnd.randint(1, count)}")
        if gen.spec.has("fork") and gen.chance(0.25):
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), "F")
        return prog

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(2, 3) if focus else gen.rnd.randint(0, 1)):
            tick, name, _, _ = gen.rnd.choice(gen.spawns)
            if gen.chance(0.1):
                name += ".1"
            elif gen.spec.has("respawn") and gen.chance(0.15):
                name += "_1"
            at = max(0, tick + gen.rnd.randint(0, 12))
            out.append((at, f"EXEC at={at} name={name} prog={','.join(self.new_program(gen))}"))
        return out
