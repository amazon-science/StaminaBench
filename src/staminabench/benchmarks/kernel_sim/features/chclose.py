"""Closing channels (see engine/features/chclose.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.channel import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("QUEUE", "URGENCY")
BROKEN = ("LOSE", "KILL")


def order_text(order: str) -> str:
    if order == "QUEUE":
        return "in the order in which they joined their queues"
    return "the most urgent first, and equally urgent ones in the order in which they joined their queues"


def broken_change(broken: str) -> str:
    """The summary of the change of `broken` to this value."""
    head = "A process that sends on a closed channel, or waits to send on a channel that closes, now "
    if broken == "KILL":
        return head + "is killed, instead of going on without its message"
    return head + "goes on without its message, instead of being killed"


class ChcloseDef(FeatureDef):
    NAME = "chclose"
    TITLE = "Closing channels"
    REQUIRES = ("channel",)
    ADDED = "Workload files can now close channels for good with the new command CLOSE"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "broken": rnd.choice(BROKEN)}

    def param_changes(self, spec, p, rnd):
        order = "URGENCY" if p["order"] == "QUEUE" else "QUEUE"
        broken = "KILL" if p["broken"] == "LOSE" else "LOSE"
        return [ParamChange("order", order, f"The processes that wait on a channel that closes now leave their "
                                            f"queues {order_text(order)}, instead of {order_text(p['order'])}"),
                ParamChange("broken", broken, broken_change(broken))]

    def section(self, spec, p):
        kill = p["broken"] == "KILL"
        urgency = (" The urgency of a process is that of its effective priority at the moment of the close, before "
                   "any of the processes leaves its queue (see Processes)." if p["order"] == "URGENCY" else "")
        sender = ("it is killed at once: the simulator writes `KILLED <sender>`, and the sender leaves its wait and "
                  "enters the state `KILLED`. Its finish tick is the tick of the close. The clean-up of its "
                  "termination follows at once (see Termination), before the next process is taken."
                  if kill else "its wait ends, so that it wakes (see Processes).")
        send = ("the process is killed at once: the simulator writes `KILLED <process>`, and the process leaves its "
                "CPU and enters the state `KILLED`. Its finish tick is the tick of the kill. The clean-up of its "
                "termination follows at once (see Termination)." if kill else "the process goes on.")
        return "\n\n".join([
            "A channel is open or closed, and at tick 0 both channels are open. A CLOSE command closes the channel of "
            "its number. When that channel is closed already, the simulator writes `CLOSE_FAILED <q>`, and nothing "
            "else happens. Otherwise the simulator writes `CHANNEL_CLOSED <q>`, and q is closed from then on: no "
            "command opens it again.",
            "Right after `CHANNEL_CLOSED`, every process that waits on q, in its queue of waiting senders or in its "
            f"queue of waiting receivers, leaves its queue, one after another, {order_text(p['order'])}.{urgency} "
            "Each process is handled before the next one is taken:\n\n"
            f"- A waiting sender does not send its message: the simulator writes `LOST <sender> <q>`, and {sender}\n"
            "- A waiting receiver receives no message: the simulator writes `EOF <receiver> <q>`, and its wait ends, "
            "so that it wakes (see Processes).\n\n"
            "A process that has terminated before its turn is skipped. The processes that leave their queues this "
            "way no longer time out (see Channels).",
            "On a closed channel q, the instructions M and R never block, and these rules replace those of the "
            "Channels section:\n\n"
            f"- `M<q>`: the message is lost: the simulator writes `LOST <process> <q>`, and {send}\n"
            "- `R<q>`: when the buffer of q is not empty, the process takes its oldest message out of the buffer, "
            "the simulator writes `RECEIVED <process> <q> <sender>`, where sender is the message, and the process "
            "goes on. When the buffer is empty, the simulator writes `EOF <process> <q>`, and the process goes on.\n\n"
            "The messages that are in the buffer of q when it closes stay there until processes receive them. No "
            "process waits on a closed channel.",
        ])

    def commands(self, spec, p):
        return ["`CLOSE at=<tick> channel=<q>` closes a channel (see Closing channels)."]

    def workload_notes(self, spec, p):
        return ["In a CLOSE command, the channel is a channel number, 1 or 2."]

    def events(self, spec, p):
        rows = [Event("CHANNEL_CLOSED", "channel", "A CLOSE command closed the channel."),
                Event("CLOSE_FAILED", "channel", "A CLOSE command named a channel that is closed already."),
                Event("LOST", "process, channel", "The message of the process on the closed channel was lost."),
                Event("EOF", "process, channel", "The process found the closed channel without a message for it.")]
        if p["broken"] == "KILL":
            rows.append(Event("KILLED", "process", "The process was killed."))
        return rows

    def states(self, spec, p):
        return [("KILLED", "it was killed")] if p["broken"] == "KILL" else []

    def report_lines(self, spec, p):
        return ["A line per channel, in ascending order: `CLOSE <q> <closed> <lost>`, where closed is the tick at "
                "which the channel was closed, or `-` when it is open at the end, and lost is the number of `LOST` "
                "events of the channel."]

    def shape_program(self, gen, p, prog, focus):
        """Receives and sends that no other process matches, so that processes wait on the channels when they
        close, and use them after."""
        for _ in range(2 if focus else 1):
            if gen.chance(0.8 if focus else 0.25):
                op = f"{'R' if gen.chance(0.6) else 'M'}{gen.rnd.randint(1, COUNT)}"
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), op)
        return prog

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(1, 2) if focus else int(gen.chance(0.5))):
            at = gen.rnd.randint(1, 25)
            out.append((at, f"CLOSE at={at} channel={gen.rnd.randint(1, COUNT)}"))
        return out
