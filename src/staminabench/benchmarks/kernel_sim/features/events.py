"""Event flags (see engine/features/events.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.events import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("MANUAL", "AUTO")
PICKS = ("FIFO", "PRIORITY")


def mode_word(mode: str) -> str:
    return "a manual flag" if mode == "MANUAL" else "an automatic flag"


def pick_text(pick: str) -> str:
    if pick == "FIFO":
        return "the process that began to wait earliest, whatever its urgency"
    return ("the most urgent process of the list, and among equally urgent ones the one that began to wait earliest")


class EventsDef(FeatureDef):
    NAME = "events"
    TITLE = "Event flags"
    ADDED = (f"The machine now has {COUNT} event flags, which processes wait for and set with the new instructions G "
             "and H, and which the new command RESET clears")

    def sample_params(self, spec, rnd):
        return {"modes": tuple(rnd.choice(MODES) for _ in range(COUNT)), "pick": rnd.choice(PICKS)}

    def param_changes(self, spec, p, rnd):
        e = rnd.randint(1, COUNT)
        old = p["modes"][e - 1]
        new = "AUTO" if old == "MANUAL" else "MANUAL"
        modes = tuple(new if k == e else m for k, m in enumerate(p["modes"], 1))
        pick = "PRIORITY" if p["pick"] == "FIFO" else "FIFO"
        return [ParamChange("modes", modes, f"Event flag {e} is now {mode_word(new)} instead of {mode_word(old)}"),
                ParamChange("pick", pick, f"An automatic flag that is set while processes wait for it now ends the "
                                          f"wait of {pick_text(pick)}, instead of {pick_text(p['pick'])}")]

    def section(self, spec, p):
        modes = p["modes"]
        urgency = (" The urgency of a process is that of its effective priority at that moment (see Processes)."
                   if p["pick"] == "PRIORITY" else "")
        return "\n\n".join([
            f"The machine has {COUNT} event flags, numbered 1 and 2. Flag 1 is {mode_word(modes[0])}, and flag 2 is "
            f"{mode_word(modes[1])}. A flag is set or clear, and at tick 0 both flags are clear. A flag has a list "
            "of the processes that wait for it, in the order in which they began to wait.",
            "When a process reaches `G<e>` and flag e is clear, the process waits for e (see Instructions). When e is "
            "set, the process goes on at once, and it does not block: a manual flag stays set, and an automatic flag "
            "becomes clear.",
            "When a process reaches `H<e>`, the simulator writes `FLAG_SET <process> <e>`, and then:\n\n"
            "- When e is a manual flag, e becomes set, or stays set when it was set already. Every process that "
            "waits for e leaves the list of e, which becomes empty. Then the wait of each of these processes ends, "
            "one after another, in the order in which they began to wait, so that each one wakes (see Processes). A "
            "process that has terminated before its turn is skipped.\n"
            "- When e is an automatic flag and the list of e is not empty, the next waiter of e leaves the list, and "
            "its wait ends, so that it wakes (see Processes). The flag stays clear. The next waiter of a flag is "
            f"{pick_text(p['pick'])}.{urgency}\n"
            "- When e is an automatic flag and the list of e is empty, e becomes set, or stays set when it was set "
            "already.\n\n"
            "The process that reached `H<e>` goes on. A flag whose setting ends the wait of a process acts the "
            "same also when a rule of the Processes section replaces the wakeup of that process: an automatic flag "
            "stays clear then too.",
            "A RESET command clears the flag of its number: the simulator writes `FLAG_RESET <e>`, and e becomes "
            "clear, also when it was clear already. The processes that wait for e go on waiting.",
        ])

    def commands(self, spec, p):
        return ["`RESET at=<tick> flag=<e>` clears an event flag (see Event flags)."]

    def workload_notes(self, spec, p):
        return ["In the instructions `G<e>` and `H<e>`, and in the key `flag` of a RESET command, e is an event flag "
                "number, 1 or 2."]

    def events(self, spec, p):
        return [Event("FLAG_SET", "process, flag", "The process set the event flag."),
                Event("FLAG_RESET", "flag", "A RESET command cleared the event flag.")]

    def block_reasons(self, spec, p):
        return [("FLAG", "a G instruction")]

    def instructions(self, spec, p):
        return [
            "`G<e>`: wait for event flag e. When e is clear, the process blocks: the simulator writes `BLOCK "
            "<process> FLAG`, and the process leaves its CPU and joins the end of the list of e. Its wait ends when "
            "a setting of e lets it go (see Event flags). When e is set, the process goes on (see Event flags).",
            "`H<e>`: set event flag e (see Event flags). The process goes on.",
        ]

    def termination(self, spec, p):
        return ["The process leaves the list of an event flag, if it waits for one."]

    def report_lines(self, spec, p):
        return ["A line per event flag, in ascending order: `FLAG <e> <state> <waiting>`, where state is `SET` or "
                "`CLEAR`, the state of the flag at the end, and waiting is the list of the names of the processes "
                "that wait for it at the end, in the order in which they began to wait, separated by commas without "
                "spaces, or `-` when no process waits for it."]

    def shape_program(self, gen, p, prog, focus):
        """Every program that uses a flag either waits for it once (G, early in the program) or sets it once or
        twice (H, late in the program). A program sets a flag when the programs before it set it at most as often
        as they wait for it, and waits for it otherwise, so that most waits end."""
        flags = list(range(1, COUNT + 1))
        gen.rnd.shuffle(flags)
        for e in flags[:2 if focus else 1]:
            if not gen.chance(0.8 if focus else 0.35):
                continue
            waits = sum(spawn[3].count(f"G{e}") for spawn in gen.spawns)
            sets = sum(spawn[3].count(f"H{e}") for spawn in gen.spawns)
            positions = gen.c_positions(prog)
            if sets > waits:
                prog = gen.insert(prog, positions[gen.rnd.randint(0, (len(positions) - 1) // 2)], f"G{e}")
                continue
            for _ in range(2 if gen.chance(0.5) else 1):
                positions = gen.c_positions(prog)
                prog = gen.insert(prog, positions[gen.rnd.randint(len(positions) // 2, len(positions) - 1)], f"H{e}")
        return prog

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(int(gen.chance(0.8 if focus else 0.25))):
            at = gen.rnd.randint(1, 12)
            out.append((at, f"RESET at={at} flag={gen.rnd.randint(1, COUNT)}"))
        return out
