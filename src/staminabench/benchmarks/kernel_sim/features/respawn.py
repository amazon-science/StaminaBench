"""Respawning (see engine/features/respawn.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

DELAYS = range(0, 7)
QUEUES = ("HEAD", "TAIL")
MAX_RESPAWNS = 3


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def head_text(spec) -> str:
    """With the queue HEAD: where a respawn enters the ready queue, with memory and the process limit."""
    memory, limit = spec.has("memory"), spec.has("maxprocs")
    if not memory and not limit:
        return "Then the respawn enters the ready queue at its head."
    at_once = ((["needs no memory or gets its block at once"] if memory else [])
               + (["passes the process limit at once"] if limit else []))
    waited = (["waited for memory"] if memory else []) + (["was held"] if limit else [])
    alloc = ", or right after its `ALLOC` event when it needs memory" if memory else ""
    who = at_once[0] if len(at_once) == 1 else f"{at_once[0]}, and that {at_once[1]},"
    return (f"A respawn that {who} enters the ready queue at its head, right after its `ARRIVE` "
            f"event{alloc}. A respawn that enters the ready queue only later, after it {' or '.join(waited)}, enters "
            "it at its tail, as those sections say.")


class RespawnDef(FeatureDef):
    NAME = "respawn"
    TITLE = "Respawning"
    ADDED = "Processes can now be respawned when they exit, with the new SPAWN key respawn"

    def sample_params(self, spec, rnd):
        return {"delay": rnd.randint(1, 4), "queue": rnd.choice(QUEUES)}

    def param_changes(self, spec, p, rnd):
        delay = rnd.choice([v for v in DELAYS if v != p["delay"] and abs(v - p["delay"]) <= 2])
        queue = "TAIL" if p["queue"] == "HEAD" else "HEAD"
        return [ParamChange("delay", delay, f"The respawn of a process that exits is now due {ticks_text(delay)} "
                                            f"after its exit, instead of {ticks_text(p['delay'])}"),
                ParamChange("queue", queue, f"A respawn now enters the ready queue at its {queue.lower()} instead of "
                                            f"its {p['queue'].lower()}")]

    def section(self, spec, p):
        delay = p["delay"]
        due = (f"tick f + {delay}, where f is its finish tick" if delay else
               "its finish tick f, the tick of its exit")
        child = " A child that an F instruction creates has no respawns." if spec.has("fork") else ""
        changed = (["a RENICE command changed the priority of a process of the series"] if spec.has("renice") else []) + (
            ["an EXEC command changed the program of a process of the series"] if spec.has("exec") else [])
        also = (", also when " + " or ".join(changed)) if changed else ""
        rules = [
            "- Its name is `<name>_<k>`, where name is the name of that SPAWN command and k is the number of respawns "
            "of the series so far, this one included. For example, when the SPAWN command of `kor` has `respawn=2`, "
            "the respawn of `kor` is `kor_1`, and the respawn of `kor_1` is `kor_2`.",
            "- It has n − 1 respawns, where n is the number of respawns of the process that exited.",
        ]
        if spec.has("edf"):
            rules.append("- When that SPAWN command has the key `deadline`, the deadline of the respawn is t + D − a, "
                         "where D is the deadline and a the `at` of that SPAWN command (see Deadlines).")
        admit = []
        if spec.has("memory"):
            admit.append("it gets its block of memory or waits for memory (see Memory)")
        if spec.has("maxprocs"):
            admit.append("the process limit can hold it (see Process limit)")
        new = (" As every new process, " + " and ".join(admit) + " before it enters the ready queue." if admit
               else "")
        enters = f"The simulator writes `ARRIVE <respawn>`, and the respawn enters the ready queue at its tail.{new}"
        if p["queue"] == "HEAD":
            enters = f"The simulator writes `ARRIVE <respawn>`.{new} " + head_text(spec)
        return "\n\n".join([
            "A SPAWN command with the key `respawn=<n>` creates a process with n respawns. A process that a SPAWN "
            f"command without that key creates has no respawns.{child} When a process with 1 or more respawns "
            "exits, that is when the simulator writes `EXIT` for it (see Termination), a respawn of it is due at "
            f"{due}. A process that is killed, by whatever rule, is not respawned, and nothing else makes a respawn "
            "due.",
            "The series of a process that a SPAWN command of the workload file created is that command, and the "
            "series of a respawn is the series of the process that it respawns. The respawns due at tick t are "
            "created in the commands step of tick t, after the commands of the workload file with `at=t` (see "
            "Ticks), one after another, in the order in which their processes exited. A respawn is created as the "
            "SPAWN command of its series would create it at tick t, with the same keys and the same values, except "
            "for these:\n\n" + "\n".join(rules) + "\n\n"
            f"So the respawn gets the priority and the program of that SPAWN command{also}. It takes over nothing "
            "from the process that exited.",
            enters,
            "A respawn that is due at tick t or later counts, in the end check of tick t, as a command of the "
            "workload file that has not taken effect yet (see Ticks).",
        ])

    def spawn_keys(self, spec, p):
        return [("respawn=<n>", f"In `respawn=<n>`, n is a number from 1 to {MAX_RESPAWNS}.")]

    def workload_notes(self, spec, p):
        return ["The processes that respawns create have names with an underscore (see Respawning); no SPAWN command "
                "uses such a name."]

    def head_entries(self, spec, p):
        if p["queue"] != "HEAD":
            return []
        waits = (["without waiting for memory"] if spec.has("memory") else []) + (
            ["without being held"] if spec.has("maxprocs") else [])
        return ["a respawn that enters it when it is created" + (", " + " and ".join(waits) if waits else "")
                + " (see Respawning)"]

    def step_notes(self, spec, p):
        return {"END": ["A respawn that is due counts as a command that has not taken effect yet (see Respawning)."],
                "COMMANDS": ["After the commands of the file, the respawns due at tick t are created (see "
                             "Respawning)."]}

    def spawn_fields(self, gen, p, name, focus):
        if not gen.chance(0.5 if focus else 0.15):
            return []
        n = 1 if not focus or gen.chance(0.5) else gen.rnd.randint(2, MAX_RESPAWNS)
        return [f"respawn={n}"]
