"""The simulator: processes, the ready queue, the policies, the steps of a tick and the report, with hooks that call
the optional features."""

import json
import sys

from .core_names import BLOCKED, EXITED, KILLED, MAX_PRIO, MIN_PRIO, READY, RUNNING, TERMINATED  # noqa: F401
from .features import FEATURES


class Proc:
    def __init__(self, name, prio, prog, order, created, parent=None):
        self.name = name
        self.prio = prio  # base priority
        self.prog = prog  # [(op, arg)], arg None for an instruction without a number
        self.pc = 0  # index of the current instruction, always a C instruction while the process lives
        self.left = prog[0][1]  # ticks left of the current C instruction
        self.state = READY
        self.cpu = None  # the CPU it runs on
        self.last_cpu = None  # the CPU it last ran on
        self.used = 0  # ticks of its current time slice that it has run
        self.keep = False  # it keeps its time slice at its next dispatch
        self.cpu_time = 0
        self.ready_time = 0
        self.finish = None
        self.order = order  # creation index
        self.created = created  # tick of creation
        self.parent = parent  # the Proc it was created from, or None


def parse_program(text):
    prog = []
    for token in text.split(","):
        op, digits = token[0], token[1:]
        prog.append((op, int(digits) if digits else None))
    return prog


def parse_line(line):
    name, *pairs = line.split()
    fields = dict(pair.split("=", 1) for pair in pairs)
    return name, fields


class CorePolicy:
    """FCFS, RR or PRIORITY. A policy orders the ready queue for the dispatch step, gives the time slice of a
    process, and says which running process the first ready process preempts, if any."""

    def __init__(self, sim, name):
        self.sim = sim
        self.name = name

    def order(self, ready):
        if self.name == "PRIORITY":
            return sorted(ready, key=lambda p: -self.sim.rank(p))  # stable: queue order among ties
        return list(ready)

    def slice_of(self, proc):
        return None if self.name == "FCFS" else self.sim.spec["slice"]

    def victim(self, first, running):
        if self.name != "PRIORITY" or not self.sim.spec["preempt"]:
            return None
        worst = min(running, key=lambda p: (self.sim.rank(p), -p.cpu))
        return worst if self.sim.rank(first) > self.sim.rank(worst) else None


class FeaturePolicy:
    """A policy that a feature adds: the feature orders the ready queue, gives the slices and picks victims."""

    def __init__(self, feature):
        self.feature = feature

    def order(self, ready):
        return self.feature.order(ready)

    def slice_of(self, proc):
        return self.feature.slice_of(proc)

    def victim(self, first, running):
        return self.feature.victim(first, running)


class Simulator:
    def __init__(self, spec, lenient=False):
        self.spec = spec
        # Lenient: instructions and commands of features that the spec lacks do nothing, as in a simulator that
        # ignores them. Only the generation of witnesses uses it.
        self.lenient = lenient
        self.ncpus = spec["cpus"]
        self.t = 0
        self.procs = []  # creation order
        self.by_name = {}
        self.ready = []  # queue order
        self.running = [None] * self.ncpus
        self.busy_ticks = [0] * self.ncpus
        self.dispatches = [0] * self.ncpus
        self.timers = []  # [wake tick, block number, proc, reason] of processes blocked until a tick
        self.block_no = 0
        self.events = []
        self.commands = []
        self.next_command = 0
        self.features = [FEATURES[name](self, params) for name, params in spec["features"].items()]
        self.by_feature = {f.NAME: f for f in self.features}
        self.instruction_owner = {op: f for f in self.features for op in f.INSTRUCTIONS}
        self.command_owner = {name: f for f in self.features for name in f.COMMANDS}
        owners = [f for f in self.features if spec["policy"] in f.POLICIES]
        self.policy = FeaturePolicy(owners[0]) if owners else CorePolicy(self, spec["policy"])

    # ------------------------------------------------------------------
    # Helpers for the features
    # ------------------------------------------------------------------

    def emit(self, *parts):
        self.events.append(" ".join(str(p) for p in (self.t,) + parts))

    def feature(self, name):
        return self.by_feature.get(name)

    def live(self):
        return [p for p in self.procs if p.state not in TERMINATED]

    def effective(self, proc):
        value = proc.prio
        for f in self.features:
            value = f.priority(proc, value)
        return value

    def rank_of(self, value):
        """Larger is more urgent."""
        return value if self.spec["urgent"] == "HIGH" else MAX_PRIO + MIN_PRIO - value

    def rank(self, proc):
        return self.rank_of(self.effective(proc))

    def raised(self, value, levels):
        """A priority `levels` levels more urgent than `value`, at most the most urgent priority."""
        if self.spec["urgent"] == "HIGH":
            return min(MAX_PRIO, value + levels)
        return max(MIN_PRIO, value - levels)

    def lowered(self, value, levels):
        """A priority `levels` levels less urgent than `value`, at least the least urgent priority."""
        if self.spec["urgent"] == "HIGH":
            return max(MIN_PRIO, value - levels)
        return min(MAX_PRIO, value + levels)

    def more_urgent(self, a, b):
        """The more urgent of two priority values."""
        return a if self.rank_of(a) >= self.rank_of(b) else b

    def current_slice(self, proc):
        slice_ = self.policy.slice_of(proc)
        if slice_ is None:
            return None
        for f in self.features:
            slice_ = f.slice_adjust(proc, slice_)
        return slice_

    def policy_order(self):
        """The ready processes in policy order: the policy's order, then the features' reorderings."""
        order = self.policy.order(self.ready)
        for f in self.features:
            order = f.reorder(order)
        return order

    def admit(self, proc, how, head=False, after=None):
        """A process that was just created enters the ready queue, unless a feature holds it. A feature that held
        it and now lets it go passes itself as `after`: then only the features after it can hold it."""
        features = self.features if after is None else self.features[self.features.index(after) + 1:]
        if not any(f.hold_arrival(proc) for f in features):
            self.enter_ready(proc, how, head)

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------

    def create(self, name, prio, prog, parent=None):
        proc = Proc(name, prio, prog, len(self.procs), self.t, parent)
        self.procs.append(proc)
        self.by_name[name] = proc
        return proc

    def enter_ready(self, proc, how, head=False):
        assert proc.state not in TERMINATED, f"{proc.name} enters the ready queue after it terminated"
        if any(f.hold_entry(proc, how) for f in self.features):
            return
        proc.state = READY
        if head:
            self.ready.insert(0, proc)
        else:
            self.ready.append(proc)
        for f in self.features:
            f.on_enter_ready(proc, how)

    def leave_cpu(self, proc, how):
        self.running[proc.cpu] = None
        proc.last_cpu = proc.cpu
        proc.cpu = None
        for f in self.features:
            f.on_leave_cpu(proc, how)

    def dispatch(self, proc, cpu):
        self.ready.remove(proc)
        proc.state = RUNNING
        proc.cpu = cpu
        self.running[cpu] = proc
        self.dispatches[cpu] += 1
        if not proc.keep:
            proc.used = 0
        proc.keep = False
        self.emit("DISPATCH", proc.name, cpu)
        for f in self.features:
            f.on_dispatch(proc, cpu)

    def block(self, proc, reason):
        """A running process blocks, or a ready one, which leaves the ready queue."""
        self.emit("BLOCK", proc.name, reason)
        if proc.state == READY:
            self.ready.remove(proc)
        else:
            self.leave_cpu(proc, "BLOCK")
        proc.state = BLOCKED
        for f in self.features:
            f.on_block(proc)

    def block_until(self, proc, reason, tick):
        """A running process blocks until the wake step of `tick`."""
        self.block(proc, reason)
        self.block_no += 1
        self.timers.append([tick, self.block_no, proc, reason])

    def wake(self, proc):
        """A blocked process wakes and enters the ready queue, unless a feature handles it instead."""
        assert proc.state not in TERMINATED, f"{proc.name} wakes after it terminated"
        if any(f.wake_instead(proc) for f in self.features):
            return
        self.emit("WAKE", proc.name)
        for f in self.features:
            f.on_wake(proc)
        self.enter_ready(proc, "WAKE")

    def terminate(self, proc, how):
        """`proc` exits (how EXITED) or is killed (how KILLED)."""
        self.emit("EXIT" if how == EXITED else "KILLED", proc.name)
        if proc.state == RUNNING:
            self.leave_cpu(proc, "TERMINATE")
        elif proc.state == READY:
            self.ready.remove(proc)
        self.timers = [timer for timer in self.timers if timer[2] is not proc]
        proc.state = how
        proc.finish = self.t
        for f in self.features:
            f.on_terminate(proc)

    def advance(self, proc):
        """The current C instruction of the running `proc` ended. Return True when it left its CPU."""
        proc.pc += 1
        if proc.pc == len(proc.prog):
            self.terminate(proc, EXITED)
            return True
        op, arg = proc.prog[proc.pc]
        proc.pc += 1  # the C instruction after it
        proc.left = proc.prog[proc.pc][1]
        if op == "I":
            self.io(proc, arg)
            return True
        if self.lenient and op not in self.instruction_owner:
            return False
        return self.instruction_owner[op].instruction(proc, op, arg)

    def io(self, proc, ticks):
        if not any(f.io(proc, ticks) for f in self.features):
            self.block_until(proc, "IO", self.t + ticks)

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    def completion_step(self):
        for cpu in range(self.ncpus):
            proc = self.running[cpu]
            if proc is None:
                continue
            if proc.left == 0 and self.advance(proc):
                continue
            if self.running[cpu] is not proc:  # the clean-up of a termination nested in its instruction ended it
                continue
            if any(f.before_expiry(proc) for f in self.features):
                continue
            slice_ = self.current_slice(proc)
            if slice_ is not None and proc.used >= slice_:
                self.emit("EXPIRE", proc.name)
                self.leave_cpu(proc, "EXPIRE")
                self.enter_ready(proc, "EXPIRE")

    def wake_step(self):
        due = sorted((timer for timer in self.timers if timer[0] == self.t), key=lambda timer: timer[1])
        for timer in due:
            if timer in self.timers:  # else its process terminated during an earlier wakeup of this step
                self.timers.remove(timer)
                self.wake(timer[2])

    def command_step(self):
        while self.next_command < len(self.commands):
            name, fields = self.commands[self.next_command]
            if int(fields["at"]) != self.t:
                break
            self.next_command += 1
            if name == "SPAWN":
                self.spawn(fields)
            elif not (self.lenient and name not in self.command_owner):
                self.command_owner[name].command(name, fields)

    def spawn(self, fields):
        proc = self.create(fields["name"], int(fields["prio"]), parse_program(fields["prog"]))
        for f in self.features:
            f.on_spawn(proc, fields)
        for f in self.features:
            f.on_create(proc, None)
        self.emit("ARRIVE", proc.name)
        self.admit(proc, "ARRIVE")

    def usable_cpus(self):
        return [c for c in range(self.ncpus) if self.running[c] is None and all(f.cpu_usable(c) for f in self.features)]

    def can_run(self, proc, cpu):
        return all(f.can_run(proc, cpu) for f in self.features)

    def pick_cpu(self, proc, cpus):
        if self.spec["cpu_pick"] == "LAST" and proc.last_cpu in cpus:
            return proc.last_cpu
        return min(cpus)

    def dispatch_step(self):
        while self.ready:
            free = self.usable_cpus()
            order = self.policy_order()
            placed = False
            for proc in order:
                cpus = [c for c in free if self.can_run(proc, c)]
                if cpus:
                    self.dispatch(proc, self.pick_cpu(proc, cpus))
                    placed = True
                    break
            if placed:
                continue
            first = order[0]
            running = [p for p in self.running if p is not None and self.can_run(first, p.cpu)]
            victim = self.victim(first, running) if running else None
            if victim is None:
                break
            cpu = victim.cpu
            self.emit("PREEMPT", victim.name)
            self.leave_cpu(victim, "PREEMPT")
            victim.keep = self.spec["keep_slice"]
            self.enter_ready(victim, "PREEMPT", head=self.spec["preempted_to"] == "HEAD")
            self.dispatch(first, cpu)

    def victim(self, first, running):
        running = [p for p in running if all(f.may_preempt(first, p) for f in self.features)]
        if not running:
            return None
        for f in self.features:
            victim = f.preempt_victim(first, running)
            if victim is not None:
                return victim
        return self.policy.victim(first, running)

    def run_step(self):
        for cpu, proc in enumerate(self.running):
            if proc is None or any(f.skips_tick(proc, cpu) for f in self.features):
                continue
            if not any(f.stalls(proc, cpu) for f in self.features):
                proc.left -= 1
            proc.used += 1
            proc.cpu_time += 1
            self.busy_ticks[cpu] += 1
            for f in self.features:
                f.ran(proc, cpu)
        for proc in self.ready:
            proc.ready_time += 1

    def finished(self):
        return (self.next_command == len(self.commands) and not self.live()
                and not any(f.busy() for f in self.features))

    def steps(self, *names):
        for name in names:
            for f in self.features:
                f.on_step(name)

    def run(self, lines):
        self.commands = [parse_line(line) for line in lines if line.strip()]
        while True:
            self.steps("START")
            if self.t > 0:
                self.completion_step()
                self.steps("COMPLETION")
            if self.finished() or self.t >= self.spec["horizon"]:
                break
            if self.spec["wake_first"]:
                self.wake_step()
                self.steps("WAKE")
                self.command_step()
                self.steps("COMMANDS")
            else:
                self.command_step()
                self.steps("COMMANDS")
                self.wake_step()
                self.steps("WAKE")
            self.dispatch_step()
            self.steps("DISPATCH")
            self.run_step()
            self.steps("RUN")
            self.t += 1
        return self.events + self.report()

    def report(self):
        lines = [f"END {self.t}"]
        for p in self.procs:
            fields = [p.name, p.state, "-" if p.finish is None else p.finish, p.cpu_time, p.ready_time]
            for f in self.features:
                fields += list(f.proc_fields(p))
            lines.append(" ".join(str(x) for x in ["PROC"] + fields))
        for cpu in range(self.ncpus):
            lines.append(f"CPU {cpu} {self.busy_ticks[cpu]} {self.dispatches[cpu]}")
        for f in self.features:
            lines += list(f.report())
        return lines


def run_workload(spec, lines, lenient=False):
    """The output lines of the simulator on a workload, for a spec in its plain-dict form."""
    return Simulator(spec, lenient).run(lines)


def main():
    spec = json.loads(open(sys.argv[1]).read())
    lines = open(sys.argv[2]).read().splitlines()
    sys.stdout.write("\n".join(run_workload(spec, lines)) + "\n")
