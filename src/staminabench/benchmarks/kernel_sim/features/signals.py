"""Signals (see engine/features/signals.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

MAX_TICKS = 4
BLOCKEDS = ("WAIT", "INTERRUPT")
ORDERS = ("FIFO", "LIFO")


def listed(items, word="and"):
    return ", ".join(items[:-1]) + f" {word} " + items[-1] if len(items) > 1 else "".join(items)


def ended_waits(spec) -> str:
    """The waits that a signal ends, as a noun phrase."""
    io = "the wait of an I instruction" + (" of a process without a device (see Devices)" if spec.has("devices")
                                            else "")
    return io + (" or of an S instruction (see Sleeping)" if spec.has("sleep") else "")


def blocked_summary(spec, blocked: str) -> str:
    waits = "the I/O wait or the sleep" if spec.has("sleep") else "the I/O wait"
    if blocked == "INTERRUPT":
        return f"A signal now ends {waits} of a blocked process at once, instead of letting its wait go on"
    return f"A signal now lets the wait of a blocked process go on, instead of ending {waits} at once"


def order_summary(order: str) -> str:
    if order == "LIFO":
        return ("A process with several handlers now runs the one it got last first, instead of the one it got "
                "first")
    return "A process with several handlers now runs the one it got first first, instead of the one it got last"


class SignalsDef(FeatureDef):
    NAME = "signals"
    TITLE = "Signals"
    ADDED = ("Workload files can now send signals to processes with the new command SIGNAL, which gives the process "
             "a handler to run before its program")

    def sample_params(self, spec, rnd):
        return {"blocked": rnd.choice(BLOCKEDS), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        blocked = "INTERRUPT" if p["blocked"] == "WAIT" else "WAIT"
        order = "LIFO" if p["order"] == "FIFO" else "FIFO"
        return [ParamChange("blocked", blocked, blocked_summary(spec, blocked)),
                ParamChange("order", order, order_summary(order))]

    def section(self, spec, p):
        sliced = spec.sliced()
        states = ["`RUNNING`", "`READY`", "`BLOCKED`"] + (["`STOPPED`"] if spec.has("stop") else [])
        waiting = (["waits for memory"] if spec.has("memory") else []) + (["is held"] if spec.has("maxprocs") else [])
        example = "when it has terminated" + (", or when it " + " or ".join(waiting) if waiting else "")
        if p["order"] == "FIFO":
            current = ("The current handler of a process is the first handler of its list, the one it got earliest. "
                       "A new handler waits until the handlers before it have ended.")
        else:
            current = ("The current handler of a process is the last handler of its list, the one it got most "
                       "recently. A new handler interrupts the handler that the process was running, if any: the "
                       "older handler stays in the list, with the ticks it has left, and it is current again when "
                       "every handler after it has ended.")
        slice_ = " it runs one tick of its time slice and" if sliced else ""
        expiry = (" and before the expiry check" if sliced else "")
        then = (" Then the process is checked for expiry, as every process that is still on its CPU. In the next run "
                "step in which it runs, it" if sliced else " In the next run step in which it runs, the process")
        paragraphs = [
            "A SIGNAL command sends a signal to the process of its name. When no process of that name has been "
            f"created, or the process is in a state other than {listed(states)}, for example {example}, the "
            "simulator writes `SIGNAL_FAILED <name>`, and nothing else happens. Otherwise the simulator writes "
            "`SIGNALED <process> <n>`, where n is the value of the key `ticks`, and the process gets a handler of n "
            "ticks, in whatever state it is.",
            "Every process has a list of handlers, in the order in which it got them; the list is empty when the "
            "process is created, and a new handler goes to the end of the list. " + current,
            "A process with handlers runs its current handler before it goes on with its program. In the run step "
            "of a tick in which it runs on its CPU (see Ticks), it runs one tick of its current handler instead of a "
            f"tick of its current C instruction:{slice_} its CPU time grows by 1, but its current C instruction does "
            "not change. A handler of n ticks ends in the run step in which the process runs its n-th tick. In the "
            f"completion step of the next tick, at the turn of its CPU, after item 1{expiry} (see Ticks), the "
            "simulator writes `HANDLED <process>`, and the handler leaves the list. Item 1 does nothing for such a "
            f"process, since it ran no tick of its C instruction.{then} runs its next current handler, or goes on "
            "with its current C instruction when its list is empty. A process that is not on a CPU runs no handler: "
            "its handlers wait in its list until it runs. A terminated process has no handlers, and the simulator "
            "writes no `HANDLED` for it.",
        ]
        if spec.has("spinlock"):
            paragraphs.append("A spinner runs no handler (see Spin locks): in the run step it spins as that section "
                              "says, and its handlers wait in its list until it is no longer a spinner.")
        if p["blocked"] == "WAIT":
            paragraphs.append("A signal changes nothing else: a `BLOCKED` process stays blocked, its wait goes on, "
                              "and it runs its handlers when it runs again after its wait.")
        else:
            paragraphs.append(
                f"A signal ends some waits. When the SIGNAL command finds the process `BLOCKED` in {ended_waits(spec)}, "
                "its wait ends at once, right after the `SIGNALED` event: the simulator writes `INTERRUPTED "
                "<process>`, and the process wakes (see Processes). The tick at which that wait was to end no longer "
                "matters. Every other wait of a `BLOCKED` process goes on, and the process runs its handlers when it "
                "runs again after its wait. A process whose wait a signal ended goes on, once its handlers have "
                "ended, with the C instruction after the instruction on which it blocked, as after every wait.")
        paragraphs.append(self.counting_text(spec))
        return "\n\n".join(paragraphs)

    def counting_text(self, spec) -> str:
        counts = ["its CPU counts the tick as busy (see Report)"]
        if spec.has("quota"):
            counts.append("the tick counts in the use of the group of the process (see CPU quotas)")
        if spec.has("cpulimit"):
            counts.append("the tick counts toward the CPU time limit (see CPU time limit)")
        if spec.has("wakeboost"):
            counts.append("the tick counts as a tick that the process ran for its wake boost (see Wake boost)")
        if spec.has("decay"):
            counts.append("the tick counts in the decay count of the process (see Priority decay)")
        if spec.has("credit"):
            counts.append("the process loses 1 credit (see Credits)")
        if spec.has("mlfq"):
            counts.append("under `MLFQ`, the tick counts toward the slice of the level of the process (see Multilevel "
                          "feedback queue)")
        if spec.has("fair"):
            counts.append("under `FAIR`, the process adds its weight to its virtual runtime (see Fair scheduling)")
        if spec.has("profile"):
            counts.append("a sample of the profile in that tick names the process (see Profile)")
        if spec.has("timeline"):
            counts.append("in the timeline of its CPU, the CPU ran the process in that tick (see CPU timeline)")
        text = ("A tick in which a process runs a handler is a tick in which it runs on its CPU, for every rule that "
                "counts such ticks or the CPU time, but it is not a tick of its C instruction: " + "; ".join(counts)
                + ".")
        left = [title for name, title in (("sjf", "Shortest job first"), ("hrrn", "Highest response ratio next"))
                if spec.has(name)]
        if left:
            text += (" The ticks left of its current C instruction do not change (see " + " and ".join(left) + ").")
        if spec.has("vfork") and spec.param("vfork", "until") == "FIRST":
            text += (" A tick of a handler is not a tick of the first C instruction of a child (see Blocking fork).")
        skips = (["is in its switch (see Context switches)"] if spec.has("switchcost") else []) + (
            ["has wake ticks left (see Idle CPUs)"] if spec.has("idle") else [])
        if skips:
            text += f" A process that {' or '.join(skips)} does not run, so that it runs no tick of a handler either."
        return text + (" A child that an F instruction creates starts with no handler." if spec.has("fork") else "")

    def commands(self, spec, p):
        return ["`SIGNAL at=<tick> name=<name> ticks=<n>` sends a signal to a process (see Signals)."]

    def workload_notes(self, spec, p):
        return [f"The name of a SIGNAL command can be any name, also one that no process has yet, and its n is a "
                f"number from 1 to {MAX_TICKS}."]

    def events(self, spec, p):
        rows = [Event("SIGNALED", "process, ticks", "The process got a handler of that many ticks."),
                Event("HANDLED", "process", "The current handler of the process ended.")]
        if p["blocked"] == "INTERRUPT":
            rows.append(Event("INTERRUPTED", "process", "A signal ended the wait of the process."))
        rows.append(Event("SIGNAL_FAILED", "name", "A SIGNAL command named no process that can take a signal."))
        return rows

    def step_notes(self, spec, p):
        between = "Between items 1 and 2" if spec.sliced() else "After item 1"
        spinner = " and is not a spinner" if spec.has("spinlock") else ""
        return {"COMPLETION": [f"{between}, the current handler of a process that ended it in tick t−1 leaves its "
                               "list (see Signals)."],
                "RUN": [f"A process on a CPU that has a handler{spinner} runs a tick of its current handler for tick "
                        "t instead of a tick of its current C instruction (see Signals)."]}

    def proc_fields(self, spec, p):
        return ["handled is the number of `HANDLED` events of the process (see Signals)"]

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(2, 4) if focus else gen.rnd.randint(0, 1)):
            tick, name, _, _ = gen.rnd.choice(gen.spawns)
            if gen.chance(0.1):
                name += ".1"
            elif gen.spec.has("respawn") and gen.chance(0.15):
                name += "_1"
            at = max(0, tick + gen.rnd.randint(-1, 12))
            out.append((at, f"SIGNAL at={at} name={name} ticks={gen.rnd.randint(1, MAX_TICKS)}"))
            if focus and gen.chance(0.35):
                again = at + gen.rnd.randint(0, 2)
                out.append((again, f"SIGNAL at={again} name={name} ticks={gen.rnd.randint(1, MAX_TICKS)}"))
        return out
