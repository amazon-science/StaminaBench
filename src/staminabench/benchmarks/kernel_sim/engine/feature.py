"""The simulator side of an optional feature.

The core calls every feature of the spec at fixed points, in registry order (engine/features/__init__.py), which is
also the order of their sections in the specification. A feature overrides only the hooks it needs and keeps its
own state, keyed by process, instead of adding attributes to the core's objects.
"""


class Feature:
    NAME = ""
    INSTRUCTIONS = ()  # letters of the program instructions the feature adds
    COMMANDS = ()  # names of the workload commands the feature adds
    SPAWN_KEYS = ()  # keys the feature adds to SPAWN commands, with integer values
    POLICIES = ()  # names of the scheduling policies the feature adds

    def __init__(self, sim, params):
        self.sim = sim
        self.params = params  # key -> value

    # Workload
    def on_spawn(self, proc, fields):
        """A SPAWN command created `proc`, before its ARRIVE event; `fields` holds the command's keys."""

    def on_create(self, proc, parent):
        """`proc` was created, by a SPAWN command (parent None) or by a feature from `parent`."""

    def on_fork(self, parent, child):
        """The F instruction of the running `parent` created `child`, after the FORK event and the admission of the
        child. The feature may make `parent` leave its CPU (the F instruction then returns True)."""

    def command(self, name, fields):
        """Process one of the feature's own commands."""
        raise NotImplementedError

    def instruction(self, proc, op, arg):
        """`proc` reached its instruction `op` `arg` while running, at the end of a burst. Return True when the
        instruction made it leave its CPU (it blocked or terminated), else False."""
        raise NotImplementedError

    def io(self, proc, ticks):
        """`proc` reached an I instruction. Return True when the feature handles it instead of the core."""
        return False

    def device_full(self, proc, d, request):
        """For devices: `proc` makes `request` to device `d`, which serves another request. Return True when the
        feature keeps the request out of the queue of the device (it then blocks `proc` itself)."""
        return False

    def on_dequeue(self, d):
        """For devices: a request left the queue of device `d`, because the device started it or its process
        terminated."""

    def make_room(self, proc):
        """For memory: no hole is large enough for `proc`, which tries to get its block. Return True when the
        feature moved or freed blocks, so that memory looks for a hole again, else False."""
        return False

    # Scheduling
    def priority(self, proc, value):
        """The effective priority of `proc` after this feature, from `value`, its value after the features before."""
        return value

    def can_run(self, proc, cpu):
        """Whether `proc` may be dispatched on `cpu`."""
        return True

    def cpu_usable(self, cpu):
        """Whether `cpu` can take a process in the dispatch step."""
        return True

    def order(self, ready):
        """For a feature policy: the ready processes in policy order, from the ready queue in queue order."""
        raise NotImplementedError

    def victim(self, first, running):
        """For a feature policy: the running process that `first`, the first ready process in policy order,
        preempts, among `running`, or None."""
        return None

    def slice_of(self, proc):
        """For a feature policy: the time slice of `proc`, or None."""
        raise NotImplementedError

    def on_dispatch(self, proc, cpu):
        """`proc` was dispatched on `cpu`, after its DISPATCH event."""

    def on_leave_cpu(self, proc, how):
        """`proc` left its CPU: how is EXPIRE, PREEMPT, BLOCK, TERMINATE or a feature's word."""

    def on_enter_ready(self, proc, how):
        """`proc` entered the ready queue: how is ARRIVE, EXPIRE, PREEMPT, WAKE or a feature's word."""

    def on_terminate(self, proc):
        """`proc` terminated, after its EXIT or KILLED event and the core's clean-up."""

    def on_block(self, proc):
        """`proc` blocked, after its BLOCK event, once it left its CPU or the ready queue."""

    def on_wake(self, proc):
        """`proc` woke, after its WAKE event and before it enters the ready queue."""

    def wake_instead(self, proc):
        """`proc` is about to wake. Return True when the feature handles it instead (the core writes no WAKE)."""
        return False

    def hold_arrival(self, proc):
        """`proc` was just created (its ARRIVE or FORK event is written) and is about to enter the ready queue.
        Return True when the feature holds it instead (it then puts it in the ready queue itself later)."""
        return False

    def hold_entry(self, proc, how):
        """`proc` is about to enter the ready queue (how as in on_enter_ready). Return True when the feature holds
        it instead (it then puts it in the ready queue itself later)."""
        return False

    def reorder(self, procs):
        """The ready processes in policy order after this feature, from their order after the policy and the
        features before."""
        return procs

    def preempt_victim(self, first, running):
        """The running process that `first`, the first ready process in policy order, preempts under this feature's
        rule, among `running`, or None. The core asks the features in registry order before the policy."""
        return None

    def may_preempt(self, first, victim):
        """Whether `first`, the first ready process in policy order, may preempt the running `victim` under this
        feature's rules. The core leaves out the running processes that a feature protects before the features and
        the policy pick a victim."""
        return True

    def slice_adjust(self, proc, slice_):
        """The time slice of `proc` after this feature, from `slice_`, its slice after the policy and the features
        before (never None here: the core asks only when the policy has slices)."""
        return slice_

    def skips_tick(self, proc, cpu):
        """Whether `proc`, on `cpu` in the run step, does not run its instruction this tick."""
        return False

    def stalls(self, proc, cpu):
        """Whether `proc`, which runs on `cpu` in the run step, runs the tick without running a tick of its current C
        instruction: its time slice, its CPU time and the `ran` hooks count the tick, but its ticks left stay."""
        return False

    def before_expiry(self, proc):
        """`proc` is still on its CPU in the completion step, after it took its next instruction (when it ended its C
        instruction) and before the expiry check. Return True when the feature made it leave its CPU; the features
        after it are then not asked."""
        return False

    # Steps
    def on_step(self, step):
        """A point of the tick: START (before the completion step), COMPLETION, WAKE, COMMANDS and DISPATCH (after
        those steps) and RUN (after the run step)."""

    def ran(self, proc, cpu):
        """`proc` ran during the run step on `cpu`, after the core counted the tick."""

    def busy(self):
        """Whether the feature still has work that keeps the simulation going after every process terminated."""
        return False

    # Report
    def proc_fields(self, proc):
        """Fields the feature appends to the PROC line of `proc`."""
        return ()

    def report(self):
        """Lines the feature adds to the end of the report, after the CPU lines."""
        return ()
