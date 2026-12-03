"""The simulator: jobs, stations, machines, queues, the dispatching rules, the steps of a tick and the report, with
hooks that call the optional features."""

import json
import sys

from .core_names import (BUSY, CANCELLED, DONE, MAX_PRIO, MIN_PRIO, QUEUED, SCRAPPED,  # noqa: F401
                         STATION_LETTERS, TERMINATED, WAITING)
from .features import FEATURES


class Job:
    def __init__(self, name, prio, route, order, created, parent=None):
        self.name = name
        self.prio = prio  # base priority
        self.route = route  # [(op, arg)], arg None for a step without a number
        self.pc = 0  # index of the route item it goes on with: while queued or busy, that of its operation
        self.left = route[0][1]  # ticks left of its operation
        self.state = None  # set when it first enters a queue or waits
        self.station = None  # the station whose queue holds it or whose machine processes it
        self.machine = None  # the machine that processes it
        self.at = None  # the station of its last operation, None before it started one
        self.moving = False  # it waits for a transfer to the station of its next operation
        self.work = 0  # ticks it was processed
        self.queue_time = 0  # ticks it waited in queues
        self.finish = None
        self.order = order  # creation index
        self.created = created  # tick of creation
        self.parent = parent  # the Job it was created from, or None

    def operation(self):
        """The station and ticks of the operation it goes on with."""
        return self.route[self.pc]


class Machine:
    def __init__(self, station, number, index):
        self.station = station
        self.number = number
        self.name = f"{station}{number}"
        self.index = index  # position in machine order
        self.job = None
        self.busy = 0  # ticks in which it processed a job
        self.starts = 0  # START events on it
        self.idle_since = 0  # tick at which its last job left it


def parse_route(text):
    route = []
    for token in text.split(","):
        op, digits = token[0], token[1:]
        route.append((op, int(digits) if digits else None))
    return route


def parse_line(line):
    name, *pairs = line.split()
    fields = dict(pair.split("=", 1) for pair in pairs)
    return name, fields


def is_operation(op):
    return op in STATION_LETTERS


class CoreRule:
    """FIFO, SPT or PRIORITY. A rule orders the queue of a station for the dispatch step and says which job on a
    machine the first queued job preempts, if any."""

    def __init__(self, sim, name):
        self.sim = sim
        self.name = name

    def order(self, queue, station):
        if self.name == "SPT":
            return self.sim.ranked(queue, lambda j: j.left)
        if self.name == "PRIORITY":
            return self.sim.ranked(queue, lambda j: -self.sim.rank(j))
        return list(queue)

    def victim(self, first, busy):
        if self.name != "PRIORITY" or not self.sim.spec["preempt"]:
            return None
        worst = min(busy, key=lambda j: (self.sim.rank(j), -j.machine.index))
        return worst if self.sim.rank(first) > self.sim.rank(worst) else None


class FeatureRule:
    """A rule that a feature adds: the feature orders the queues and picks victims."""

    def __init__(self, feature):
        self.feature = feature

    def order(self, queue, station):
        return self.feature.order(queue, station)

    def victim(self, first, busy):
        return self.feature.victim(first, busy)


class Simulator:
    def __init__(self, spec, lenient=False):
        self.spec = spec
        # Lenient: steps, commands and release keys of features that the spec lacks do nothing, as in a simulator
        # that ignores them. Only the generation of witnesses uses it.
        self.lenient = lenient
        self.t = 0
        self.stations = STATION_LETTERS[:len(spec["stations"])]
        self.machines = []  # machine order
        for station, count in zip(self.stations, spec["stations"]):
            for number in range(1, count + 1):
                self.machines.append(Machine(station, number, len(self.machines)))
        self.machine_by_name = {m.name: m for m in self.machines}
        self.queues = {s: [] for s in self.stations}
        self.jobs = []  # creation order
        self.by_name = {}
        self.timers = []  # [wake tick, wait number, job, reason] of jobs that wait until a tick
        self.wait_no = 0
        self.events = []
        self.commands = []
        self.next_command = 0
        self.features = [FEATURES[name](self, params) for name, params in spec["features"].items()]
        self.by_feature = {f.NAME: f for f in self.features}
        self.step_owner = {op: f for f in self.features for op in f.STEPS}
        self.command_owner = {name: f for f in self.features for name in f.COMMANDS}
        owners = [f for f in self.features if spec["rule"] in f.RULES]
        self.rule = FeatureRule(owners[0]) if owners else CoreRule(self, spec["rule"])

    # ------------------------------------------------------------------
    # Helpers for the features
    # ------------------------------------------------------------------

    def emit(self, *parts):
        self.events.append(" ".join(str(p) for p in (self.t,) + parts))

    def feature(self, name):
        return self.by_feature.get(name)

    def live(self):
        return [j for j in self.jobs if j.state not in TERMINATED]

    def station_machines(self, station):
        return [m for m in self.machines if m.station == station]

    def effective(self, job):
        value = job.prio
        for f in self.features:
            value = f.priority(job, value)
        return value

    def operation_ticks(self, job):
        """All the ticks of the operation that `job` goes on with: the number of its step, after the features."""
        ticks = job.operation()[1]
        for f in self.features:
            ticks = f.operation_ticks(job, ticks)
        return ticks

    def rank_of(self, value):
        """Larger is more urgent."""
        return value if self.spec["urgent"] == "HIGH" else MAX_PRIO + MIN_PRIO - value

    def rank(self, job):
        return self.rank_of(self.effective(job))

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

    def tie(self, job, queue):
        """The tie-break of the rules: queue order or creation order."""
        return queue.index(job) if self.spec["ties"] == "QUEUE" else job.order

    def ranked(self, queue, key):
        """The jobs of `queue` sorted by `key`, the jobs with equal keys by the tie-break of the spec."""
        return sorted(queue, key=lambda j: (key(j), self.tie(j, queue)))

    def rule_order(self, station):
        """The queued jobs of `station` in rule order: the rule's order, then the features' reorderings."""
        order = self.rule.order(self.queues[station], station)
        for f in self.features:
            order = f.reorder(order, station)
        # The jobs that a feature leaves out of the rule order come last, whatever the reorderings, so that they
        # neither start nor preempt while another job of the queue can.
        out = [j for j in order if any(f.left_out(j) for f in self.features)]
        return [j for j in order if j not in out] + out

    def admit(self, job, after=None):
        """A job that was just created moves to the station of its first operation, unless a feature holds it. A
        feature that held it and now lets it go passes itself as `after`: then only the features after it can hold
        it."""
        features = self.features if after is None else self.features[self.features.index(after) + 1:]
        if not any(f.hold_arrival(job) for f in features):
            self.move(job, "RELEASE")

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------

    def create(self, name, prio, route, parent=None):
        job = Job(name, prio, route, len(self.jobs), self.t, parent)
        self.jobs.append(job)
        self.by_name[name] = job
        return job

    def enter_queue(self, job, station, how, head=False):
        assert job.state not in TERMINATED, f"{job.name} enters a queue after it terminated"
        if any(f.hold_entry(job, station, how) for f in self.features):
            return
        job.state = QUEUED
        job.station = station
        if head or any(f.queue_head(job, station, how) for f in self.features):
            self.queues[station].insert(0, job)
        else:
            self.queues[station].append(job)
        self.emit("QUEUE", job.name, station)
        for f in self.features:
            f.on_queue(job, station, how)

    def leave_machine(self, job, how):
        """`job` leaves its machine and is between two states until its caller places it. A feature may terminate it
        in on_leave_machine: callers check `job.state in TERMINATED` afterwards."""
        machine = job.machine
        machine.job = None
        machine.idle_since = self.t
        job.machine = None
        job.state = None
        for f in self.features:
            f.on_leave_machine(job, machine, how)

    def start(self, job, machine):
        self.queues[job.station].remove(job)
        job.state = BUSY
        job.machine = machine
        job.at = machine.station
        machine.job = job
        machine.starts += 1
        self.emit("START", job.name, machine.name)
        for f in self.features:
            f.on_start(job, machine)

    def wait(self, job, reason):
        """A job begins to wait: a job between two steps of its route, a queued one, which leaves its queue, or one
        on a machine, which leaves it."""
        self.emit("WAIT", job.name, reason)
        if job.state == QUEUED:
            self.queues[job.station].remove(job)
        elif job.state == BUSY:
            self.leave_machine(job, "WAIT")
            if job.state in TERMINATED:
                return
        job.state = WAITING
        for f in self.features:
            f.on_wait(job)

    def wait_until(self, job, reason, tick):
        """A job waits until the wakeups step of `tick`."""
        self.wait(job, reason)
        self.wait_no += 1
        self.timers.append([tick, self.wait_no, job, reason])

    def wake(self, job):
        """The wait of `job` ended: it wakes and goes on with its route, unless a feature handles it instead."""
        assert job.state not in TERMINATED, f"{job.name} wakes after it terminated"
        if any(f.wake_instead(job) for f in self.features):
            return
        self.emit("WAKE", job.name)
        for f in self.features:
            f.on_wake(job)
        self.resume(job)

    def resume(self, job):
        """`job`, whose wait ended, goes on: after a transfer it enters the queue of the station it moved to, else it
        goes on with its route."""
        if job.moving:
            job.moving = False
            self.enter_queue(job, job.operation()[0], "MOVE")
        else:
            self.proceed(job)

    def terminate(self, job, how):
        """`job` finished its route (how DONE) or a feature ended it (how CANCELLED or SCRAPPED)."""
        self.emit(how, job.name)
        if job.state == BUSY:
            self.leave_machine(job, "TERMINATE")
        elif job.state == QUEUED:
            self.queues[job.station].remove(job)
        self.timers = [timer for timer in self.timers if timer[2] is not job]
        job.moving = False
        job.state = how
        job.finish = self.t
        for f in self.features:
            f.on_terminate(job)

    def proceed(self, job):
        """`job`, off any machine and queue, goes on with its route: it takes its next step, or moves to the station
        of its next operation, or finishes its route."""
        if any(f.hold_proceed(job) for f in self.features):
            return
        while True:
            if job.pc == len(job.route):
                self.terminate(job, DONE)
                return
            op, arg = job.route[job.pc]
            if is_operation(op):
                self.move(job)
                return
            job.pc += 1
            if op == "W":
                if not any(f.cure(job, arg) for f in self.features):
                    self.wait_until(job, "CURE", self.t + arg)
                return
            if self.lenient and op not in self.step_owner:
                continue
            if self.step_owner[op].step(job, op, arg):
                return

    def move(self, job, how="MOVE", after=None):
        """`job` moves to the station of its next operation, with all the ticks of that operation left; how is RELEASE
        for a job that was just created. The features can change its operation first (before_move) and then hold the
        move (hold_move). A feature that held it and now lets it go on passes itself as `after`: then only the
        features after it can hold it, and the job keeps its operation and its ticks left."""
        if after is None:
            for f in self.features:
                f.before_move(job, how)
            job.left = self.operation_ticks(job)
            features = self.features
        else:
            features = self.features[self.features.index(after) + 1:]
        station = job.operation()[0]
        if any(f.hold_move(job, station, how) for f in features):
            return
        transfer = self.spec["transfer"]
        if transfer and job.at is not None and station != job.at:
            job.moving = True
            self.wait_until(job, "MOVE", self.t + transfer)
        else:
            self.enter_queue(job, station, how)

    def preempt(self, victim):
        """`victim` is preempted: it leaves its machine and enters the queue of its station again."""
        self.emit("PREEMPT", victim.name, victim.machine.name)
        self.leave_machine(victim, "PREEMPT")
        if victim.state in TERMINATED:
            return
        if not self.spec["resume"]:
            victim.left = self.operation_ticks(victim)
        self.enter_queue(victim, victim.at, "PREEMPT", head=self.spec["preempted_to"] == "HEAD")

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    def completion_step(self):
        for machine in self.machines:
            job = machine.job
            if job is None or job.left > 0:
                continue
            if any(f.before_finish(job, machine) for f in self.features):
                continue
            self.emit("FINISH", job.name, machine.name)
            self.leave_machine(job, "FINISH")
            if job.state in TERMINATED:
                continue
            job.pc += 1
            self.proceed(job)

    def wake_step(self):
        due = sorted((timer for timer in self.timers if timer[0] == self.t), key=lambda timer: timer[1])
        for timer in due:
            if timer in self.timers:  # else its job terminated during an earlier wakeup of this step
                self.timers.remove(timer)
                self.wake(timer[2])

    def command_step(self):
        while self.next_command < len(self.commands):
            name, fields = self.commands[self.next_command]
            if int(fields["at"]) != self.t:
                break
            self.next_command += 1
            if name == "RELEASE":
                self.release(fields)
            elif not (self.lenient and name not in self.command_owner):
                self.command_owner[name].command(name, fields)

    def release(self, fields):
        job = self.create(fields["name"], int(fields["prio"]), parse_route(fields["route"]))
        for f in self.features:
            f.on_release(job, fields)
        for f in self.features:
            f.on_create(job, None)
        self.emit("RELEASE", job.name)
        self.admit(job)

    def idle_machines(self, station):
        return [m for m in self.station_machines(station)
                if m.job is None and all(f.machine_usable(m) for f in self.features)]

    def can_start(self, job, machine):
        return all(f.can_start(job, machine) for f in self.features)

    def pick_machine(self, job, machines):
        for f in self.features:
            machine = f.pick_machine(job, machines)
            if machine is not None:
                return machine
        if self.spec["machine_pick"] == "IDLE":
            return min(machines, key=lambda m: (m.idle_since, m.index))
        return machines[0]

    def dispatch_step(self):
        for station in self.stations:
            self.dispatch_station(station)

    def dispatch_station(self, station):
        while self.queues[station]:
            idle = self.idle_machines(station)
            order = self.rule_order(station)
            placed = False
            for job in order:
                machines = [m for m in idle if self.can_start(job, m)]
                if machines:
                    self.start(job, self.pick_machine(job, machines))
                    placed = True
                    break
            if placed:
                continue
            first = order[0]
            busy = [m.job for m in self.station_machines(station) if m.job is not None and self.can_start(first, m)]
            victim = self.victim(first, busy) if busy else None
            if victim is None:
                break
            machine = victim.machine
            self.preempt(victim)
            if first.state != QUEUED or first.station != station:
                # As the victim left, a feature ended `first` or took it out of the queue (the orphans of a cancelled
                # victim, an outsourcing that a job entering the queue triggered): it does not start.
                continue
            self.start(first, machine)

    def victim(self, first, busy):
        busy = [j for j in busy if all(f.may_preempt(first, j) for f in self.features)]
        if not busy:
            return None
        for f in self.features:
            victim = f.preempt_victim(first, busy)
            if victim is not None:
                return victim
        return self.rule.victim(first, busy)

    def run_step(self):
        for machine in self.machines:
            job = machine.job
            if job is None or any(f.skips_tick(job, machine) for f in self.features):
                continue
            if not any(f.stalls(job, machine) for f in self.features):
                job.left -= 1
            job.work += 1
            machine.busy += 1
            for f in self.features:
                f.ran(job, machine)
        for station in self.stations:
            for job in self.queues[station]:
                job.queue_time += 1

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
            self.steps("PRE_DISPATCH")
            self.dispatch_step()
            self.steps("DISPATCH")
            self.run_step()
            self.steps("RUN")
            self.t += 1
        return self.events + self.report()

    def report(self):
        lines = [f"END {self.t}"]
        for j in self.jobs:
            fields = [j.name, j.state, "-" if j.finish is None else j.finish, j.work, j.queue_time]
            for f in self.features:
                fields += list(f.job_fields(j))
            lines.append(" ".join(str(x) for x in ["JOB"] + fields))
        for m in self.machines:
            lines.append(f"MACHINE {m.name} {m.busy} {m.starts}")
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
