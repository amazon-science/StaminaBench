"""Channels (see engine/features/channel.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.channel import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

SERVES = ("FIFO", "PRIORITY")
MAX_CAPACITY = 2
MIN_TIMEOUT, MAX_TIMEOUT = 4, 14


def serve_text(serve: str) -> str:
    if serve == "FIFO":
        return "the process that joined the queue earliest, whatever its urgency"
    return "the most urgent process of the queue, and among equally urgent ones the first of them in the queue"


def capacity_text(n: int) -> str:
    return "1 message" if n == 1 else f"{n} messages"


class ChannelDef(FeatureDef):
    NAME = "channel"
    TITLE = "Channels"
    ADDED = (f"The machine now has {COUNT} message channels, on which processes send and receive messages with the "
             "new instructions M and R")

    def sample_params(self, spec, rnd):
        return {"capacities": tuple(rnd.randint(0, MAX_CAPACITY) for _ in range(COUNT)), "serve": rnd.choice(SERVES),
                "timeout": rnd.randint(6, 12)}

    def param_changes(self, spec, p, rnd):
        q = rnd.randint(1, COUNT)
        old = p["capacities"][q - 1]
        new = rnd.choice([v for v in range(MAX_CAPACITY + 1) if v != old])
        capacities = tuple(new if k == q else c for k, c in enumerate(p["capacities"], 1))
        serve = "PRIORITY" if p["serve"] == "FIFO" else "FIFO"
        timeout = rnd.choice([v for v in range(MIN_TIMEOUT, MAX_TIMEOUT + 1)
                              if v != p["timeout"] and abs(v - p["timeout"]) <= 3])
        return [ParamChange("capacities", capacities, f"Channel {q} now has a capacity of {capacity_text(new)} "
                                                      f"instead of {capacity_text(old)}"),
                ParamChange("serve", serve, f"A channel now serves {serve_text(serve)} of its waiting senders or "
                                            f"receivers first, instead of {serve_text(p['serve'])}"),
                ParamChange("timeout", timeout, f"A process now waits at most {timeout} ticks to send or receive on a "
                                                f"channel instead of {p['timeout']}")]

    def section(self, spec, p):
        caps = p["capacities"]
        urgency = (" The urgency of a process is that of its effective priority at that moment (see Processes)."
                   if p["serve"] == "PRIORITY" else "")
        return (f"The machine has {COUNT} channels, numbered 1 and 2, which carry messages. A message is the name of "
                f"the process that sent it. Channel 1 has a capacity of {capacity_text(caps[0])}, and channel 2 has "
                f"a capacity of {capacity_text(caps[1])}. A channel has a buffer, which holds at most as many "
                "messages as its capacity, oldest first; a channel with a capacity of 0 never holds a message, and a "
                "message on it passes only from a sender to a receiver directly. A channel also has a queue of "
                "waiting senders and a queue of waiting receivers, each in queue order. The next waiting sender or "
                f"receiver of a queue is {serve_text(p['serve'])}.{urgency}\n\n"
                "When a process reaches `M<q>`, it sends a message on channel q:\n\n"
                "1. When the queue of waiting receivers of q is not empty, its next waiting receiver leaves the "
                "queue and receives the message: the simulator writes `SENT <process> <q>` and then `RECEIVED "
                "<receiver> <q> <process>`, and the wait of the receiver ends, so that it wakes (see Processes). The "
                "process goes on.\n"
                "2. Otherwise, when the buffer of q holds fewer messages than its capacity, the simulator writes "
                "`SENT <process> <q>`, the message goes to the end of the buffer, and the process goes on.\n"
                "3. Otherwise the process waits as a sender (see Instructions).\n\n"
                "When a process reaches `R<q>`, it receives a message on channel q:\n\n"
                "1. When the buffer of q is not empty, the process takes its oldest message out of the buffer, and "
                "the simulator writes `RECEIVED <process> <q> <sender>`, where sender is the message. Then, when the "
                "queue of waiting senders of q is not empty, its next waiting sender leaves the queue and sends its "
                "message: the simulator writes `SENT <sender> <q>`, the message goes to the end of the buffer, and "
                "the wait of the sender ends, so that it wakes (see Processes). The process goes on.\n"
                "2. Otherwise, when the queue of waiting senders of q is not empty, its next waiting sender leaves "
                "the queue and the process receives its message: the simulator writes `SENT <sender> <q>` and then "
                "`RECEIVED <process> <q> <sender>`, and the wait of the sender ends, so that it wakes (see "
                "Processes). The process goes on.\n"
                "3. Otherwise the process waits as a receiver (see Instructions).\n\n"
                f"A process waits to send or receive on a channel for at most {p['timeout']} ticks. When it is still "
                f"in a queue of waiting senders or receivers at tick t + {p['timeout']}, where t is the tick of the "
                "completion step in which it took its M or R instruction, it times out in the wakeup step of that "
                "tick (see Ticks): the simulator writes `CHANNEL_TIMEOUT <process> <q>`, the process leaves the "
                "queue, and its wait ends, so that it wakes (see Processes). A sender that times out does not send "
                "its message, and a receiver that times out receives none. The processes that time out at the same "
                "tick do so one after another, in the order in which they blocked.")

    def workload_notes(self, spec, p):
        return ["In the instructions `M<q>` and `R<q>`, q is a channel number, 1 or 2."]

    def events(self, spec, p):
        return [Event("SENT", "process, channel", "The process sent a message on the channel."),
                Event("RECEIVED", "process, channel, sender",
                      "The process received on the channel the message of the sender."),
                Event("CHANNEL_TIMEOUT", "process, channel",
                      "The wait of the process to send or receive on the channel timed out.")]

    def block_reasons(self, spec, p):
        return [("SEND", "an M instruction"), ("RECV", "an R instruction")]

    def instructions(self, spec, p):
        closed = " On a closed channel, the process never blocks (see Closing channels)." if spec.has("chclose") else ""
        return [
            "`M<q>`: send a message on channel q (see Channels). When the process cannot send it at once, it "
            "blocks: the simulator writes `BLOCK <process> SEND`, and the process leaves its CPU and joins the tail "
            "of the queue of waiting senders of q. Its wait ends when it sends its message or the wait times out (see "
            "Channels)." + closed,
            "`R<q>`: receive a message on channel q (see Channels). When the process cannot receive one at once, it "
            "blocks: the simulator writes `BLOCK <process> RECV`, and the process leaves its CPU and joins the tail "
            "of the queue of waiting receivers of q. Its wait ends when it receives a message or the wait times out "
            "(see Channels)." + closed,
        ]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the waits on channels that time out at tick t time out (see Channels)."]}

    def termination(self, spec, p):
        return ["The process leaves the queue of waiting senders or receivers of a channel, if it is in one; the "
                "message of a waiting sender is not sent. The messages that the process sent earlier stay in the "
                "buffers."]

    def report_lines(self, spec, p):
        return ["A line per channel, in ascending order: `CHANNEL <q> <buffered> <senders> <receivers>`, where "
                "buffered is the number of messages in its buffer at the end, and senders and receivers are the "
                "numbers of processes in its queues of waiting senders and receivers at the end."]

    def shape_program(self, gen, p, prog, focus):
        """The processes that use a channel pair up: the first of a pair sends one or two messages on it, and the
        second receives as many, so that sends and receives balance. A channel with an unpaired sender is picked
        first."""
        if not gen.chance(0.9 if focus else 0.35):
            return prog
        users = {q: [spawn[3] for spawn in gen.spawns if f"M{q}" in spawn[3] or f"R{q}" in spawn[3]]
                 for q in range(1, COUNT + 1)}
        odd = [q for q in users if len(users[q]) % 2 == 1]
        if odd:
            q = gen.rnd.choice(odd)
            ops = [f"R{q}"] * users[q][-1].count(f"M{q}")
        else:
            q = 1 if gen.chance(0.6) else 2
            ops = [f"M{q}"] * gen.rnd.randint(1, 2)
        for op in ops:
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), op)
        return prog
