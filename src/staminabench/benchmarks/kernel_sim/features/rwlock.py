"""Read-write locks (see engine/features/rwlock.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.rwlock import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

PREFERS = ("READERS", "WRITERS", "FIFO")


def prefer_text(prefer: str) -> str:
    return {"READERS": "prefers readers", "WRITERS": "prefers writers",
            "FIFO": "serves its wait queue in order"}[prefer]


def shared_rule(prefer: str) -> str:
    """When a process that reaches Q takes the lock at once."""
    if prefer == "READERS":
        return "when l is free or held shared"
    if prefer == "WRITERS":
        return "when l is free, or when l is held shared and no writer is in its wait queue"
    return "when l is free, or when l is held shared and its wait queue is empty"


def pass_rule(prefer: str) -> str:
    if prefer == "READERS":
        return ("When l is not held exclusively and its wait queue holds readers, all these readers take l shared. "
                "Otherwise, when l is free and its wait queue holds a writer, the writer that joined the wait queue earliest, whatever its urgency, "
                "takes l exclusively. In every other case, nothing happens.")
    if prefer == "WRITERS":
        return ("When l is free and its wait queue holds a writer, the writer that joined the wait queue earliest, whatever its urgency, takes l "
                "exclusively. When its wait queue holds no writer and l is not held exclusively, all the readers of "
                "the wait queue take l shared. In every other case, nothing happens, so that readers keep waiting "
                "while a writer waits.")
    return ("When the first process of the wait queue is a writer and l is free, that writer takes l exclusively. "
            "When the first process of the wait queue is a reader and l is not held exclusively, the readers at the "
            "start of the wait queue take l shared: the first process and every reader after it up to the first "
            "writer or the end of the wait queue. In every other case, nothing happens.")


class RwlockDef(FeatureDef):
    NAME = "rwlock"
    TITLE = "Read-write locks"
    ADDED = (f"The machine now has {COUNT} read-write locks, which processes take with the new instructions Q and E "
             "and release with the new instruction X")

    def sample_params(self, spec, rnd):
        return {"prefer": rnd.choice(PREFERS)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("prefer", new, f"A read-write lock now {prefer_text(new)}, instead of the rule that it "
                                           f"{prefer_text(p['prefer'])}")
                for new in PREFERS if new != p["prefer"]]

    def section(self, spec, p):
        prefer = p["prefer"]
        return (f"The machine has {COUNT} read-write locks, numbered 1 and 2. A lock is free, held shared by one or "
                "more processes, or held exclusively by one process. A lock has a wait queue of processes, in queue "
                "order. A process in it is a reader when it waits to take the lock shared, after a Q instruction, "
                "and a writer when it waits to take it exclusively, after an E instruction. A process can hold both "
                "locks at once.\n\n"
                f"Each lock {prefer_text(prefer)}. A process that reaches `Q<l>` takes l shared at once "
                f"{shared_rule(prefer)}. A process that reaches `E<l>` takes l exclusively at once when l is free. "
                "Otherwise the process waits (see Instructions).\n\n"
                "When a process releases lock l, the simulator writes `RWUNLOCK <process> <l>`. When the process "
                "held l exclusively, or it was the last process that held l shared, l becomes free. Then l passes "
                "on. The lock also passes on when a process leaves its wait queue because it terminates (see "
                "Termination).\n\n"
                f"To pass on lock l: {pass_rule(prefer)} The processes that take l leave the wait queue and hold l, "
                "one after another in queue order, and the simulator writes `RLOCK <process> <l>` for each one that "
                "takes it shared and `WLOCK <process> <l>` for each one that takes it exclusively. After all of them "
                "hold l, the wait of each of them ends, in the same order, so that it wakes (see Processes).")

    def workload_notes(self, spec, p):
        return ["In the instructions `Q<l>`, `E<l>` and `X<l>`, l is a read-write lock number, 1 or 2. A process "
                "never reaches `Q<l>` or `E<l>` while it holds lock l."]

    def events(self, spec, p):
        return [Event("RLOCK", "process, lock", "The process took the read-write lock shared."),
                Event("WLOCK", "process, lock", "The process took the read-write lock exclusively."),
                Event("RWUNLOCK", "process, lock", "The process released the read-write lock.")]

    def block_reasons(self, spec, p):
        return [("READ", "a Q instruction"), ("WRITE", "an E instruction")]

    def instructions(self, spec, p):
        return [
            "`Q<l>`: take read-write lock l shared. When the process can take l at once (see Read-write locks), the "
            "simulator writes `RLOCK <process> <l>`, and the process goes on. Otherwise the process blocks: the "
            "simulator writes `BLOCK <process> READ`, and the process leaves its CPU and joins the tail of the wait "
            "queue of l as a reader. Its wait ends when it takes l (see Read-write locks).",
            "`E<l>`: take read-write lock l exclusively. When the process can take l at once (see Read-write "
            "locks), the simulator writes `WLOCK <process> <l>`, and the process goes on. Otherwise the process "
            "blocks: the simulator writes `BLOCK <process> WRITE`, and the process leaves its CPU and joins the tail "
            "of the wait queue of l as a writer. Its wait ends when it takes l (see Read-write locks).",
            "`X<l>`: release read-write lock l. When the process holds l, shared or exclusively, it releases l (see "
            "Read-write locks) and goes on. When it does not hold l, the instruction does nothing.",
        ]

    def termination(self, spec, p):
        return ["The process leaves the wait queue of a read-write lock, if it is in one, and that lock passes on "
                "(see Read-write locks). Then each read-write lock that it holds is released, in ascending order of "
                "lock number (see Read-write locks)."]

    def report_lines(self, spec, p):
        return ["A line per read-write lock, in ascending order: `RWLOCK <l> <mode> <holders> <waiting>`, where mode "
                "is `FREE`, `SHARED` or `EXCLUSIVE` by how the lock is held at the end, holders is the number of "
                "processes that hold it at the end, and waiting is the number of processes in its wait queue at the "
                "end."]

    def shape_program(self, gen, p, prog, focus):
        """Q or E with an X after it, for one or both locks. A program takes lock 1 before lock 2, so that two
        programs never wait for each other's lock."""
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.4):
                continue
            free = [lock for lock in range(1, COUNT + 1) if f"Q{lock}" not in prog and f"E{lock}" not in prog]
            if not free:
                break
            lock = gen.rnd.choice(free)
            op = "Q" if gen.chance(0.6) else "E"
            taken = [k for k, o in enumerate(prog) if o[0] in "QE"]
            if not taken:
                positions = gen.c_positions(prog)
            elif lock > int(prog[taken[0]][1:]):
                positions = [k for k in gen.c_positions(prog) if k > taken[0]]
            else:
                positions = [k for k in gen.c_positions(prog) if k < taken[0]]
            i = gen.rnd.choice(positions)
            prog = gen.insert(prog, i, f"{op}{lock}")
            if gen.chance(0.9):
                j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
                prog = gen.insert(prog, j, f"X{lock}")
        return prog
