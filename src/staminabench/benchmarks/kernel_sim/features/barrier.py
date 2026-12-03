"""Barriers (see engine/features/barrier.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.barrier import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("ARRIVAL", "URGENCY")
MIN_SIZE, MAX_SIZE = 2, 4
MIN_TIMEOUT, MAX_TIMEOUT = 4, 14


def order_text(order: str) -> str:
    if order == "ARRIVAL":
        return "in the order in which they arrived"
    return "the most urgent first, and equally urgent ones in the order in which they arrived"


class BarrierDef(FeatureDef):
    NAME = "barrier"
    TITLE = "Barriers"
    ADDED = f"The machine now has {COUNT} barriers, at which processes wait for each other with the new instruction B"

    def sample_params(self, spec, rnd):
        return {"sizes": tuple(rnd.randint(MIN_SIZE, MAX_SIZE) for _ in range(COUNT)),
                "order": rnd.choice(ORDERS), "timeout": rnd.randint(6, 12)}

    def param_changes(self, spec, p, rnd):
        b = rnd.randint(1, COUNT)
        old = p["sizes"][b - 1]
        new = rnd.choice([v for v in range(MIN_SIZE, MAX_SIZE + 1) if v != old])
        sizes = tuple(new if k == b else s for k, s in enumerate(p["sizes"], 1))
        order = "URGENCY" if p["order"] == "ARRIVAL" else "ARRIVAL"
        timeout = rnd.choice([v for v in range(MIN_TIMEOUT, MAX_TIMEOUT + 1)
                              if v != p["timeout"] and abs(v - p["timeout"]) <= 3])
        return [ParamChange("sizes", sizes, f"Barrier {b} now has the size {new} instead of {old}"),
                ParamChange("order", order, f"The processes that wait at a barrier that opens now wake "
                                            f"{order_text(order)}, instead of {order_text(p['order'])}"),
                ParamChange("timeout", timeout, f"A process now waits at most {timeout} ticks at a barrier instead "
                                                f"of {p['timeout']}")]

    def section(self, spec, p):
        sizes = p["sizes"]
        urgency = (" The urgency of a process is that of its effective priority at the moment the barrier opens "
                   "(see Processes)." if p["order"] == "URGENCY" else "")
        timeout = p["timeout"]
        return (f"The machine has {COUNT} barriers, numbered 1 and 2. Barrier 1 has the size {sizes[0]}, and "
                f"barrier 2 has the size {sizes[1]}. A barrier has a list of the processes that wait at it, in the "
                "order in which they arrived.\n\n"
                "When a process reaches `B<b>` and fewer processes than the size of b minus 1 wait at b, the "
                "process waits at b (see Instructions). Otherwise the process opens barrier b: the simulator writes "
                "`BARRIER_OPEN <process> <b>`, and every process that waits at b leaves the list, which becomes "
                f"empty. Then the wait of each of these processes ends, one after another, {order_text(p['order'])}, "
                f"so that each one wakes (see Processes).{urgency} The process that opened the barrier does not "
                "block and goes on.\n\n"
                f"A process waits at a barrier for at most {timeout} ticks. When it still waits at tick t + "
                f"{timeout}, where t is the tick of the completion step in which it took its B instruction, it "
                "times out in the wakeup step of that tick (see Ticks): the simulator writes `BARRIER_TIMEOUT "
                "<process> <b>`, the process leaves the list of b, and its wait ends, so that it wakes (see "
                "Processes). The processes that time out at the same tick do so one after another, in the order in "
                "which they blocked.")

    def workload_notes(self, spec, p):
        return ["In the instruction `B<b>`, b is a barrier number, 1 or 2."]

    def events(self, spec, p):
        return [Event("BARRIER_OPEN", "process, barrier", "The process opened the barrier."),
                Event("BARRIER_TIMEOUT", "process, barrier", "The wait of the process at the barrier timed out.")]

    def block_reasons(self, spec, p):
        return [("BARRIER", "a B instruction")]

    def instructions(self, spec, p):
        return ["`B<b>`: arrive at barrier b. When the process does not open the barrier (see Barriers), it blocks: "
                "the simulator writes `BLOCK <process> BARRIER`, and the process leaves its CPU and joins the end of "
                "the list of b. Its wait ends when the barrier opens or the wait times out (see Barriers). When the "
                "process opens the barrier, it goes on."]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the waits at barriers that time out at tick t time out (see Barriers)."]}

    def termination(self, spec, p):
        return ["The process leaves the list of a barrier, if it waits at one."]

    def report_lines(self, spec, p):
        return ["A line per barrier, in ascending order: `BARRIER <b> <waiting> <opened>`, where waiting is the "
                "number of processes that wait at the barrier at the end and opened is the number of times it "
                "opened."]

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.8 if focus else 0.35):
                b = 1 if gen.chance(0.6) else 2
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), f"B{b}")
        return prog
