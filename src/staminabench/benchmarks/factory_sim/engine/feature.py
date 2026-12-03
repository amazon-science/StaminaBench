"""The simulator side of an optional feature.

The core calls every feature of the spec at fixed points, in registry order (engine/features/__init__.py), which is
also the order of their sections in the specification. A feature overrides only the hooks it needs and keeps its
own state, keyed by job or machine, instead of adding attributes to the core's objects.
"""


class Feature:
    NAME = ""
    STEPS = ()  # letters of the route steps the feature adds
    COMMANDS = ()  # names of the workload commands the feature adds
    RELEASE_KEYS = ()  # keys the feature adds to RELEASE commands
    RULES = ()  # names of the dispatching rules the feature adds

    def __init__(self, sim, params):
        self.sim = sim
        self.params = params  # key -> value

    # Workload
    def on_release(self, job, fields):
        """A RELEASE command created `job`, before its RELEASE event; `fields` holds the command's keys."""

    def on_create(self, job, parent):
        """`job` was created, by a RELEASE command (parent None) or by a feature from `parent`."""

    def command(self, name, fields):
        """Process one of the feature's own commands."""
        raise NotImplementedError

    def step(self, job, op, arg):
        """`job` takes its route step `op` `arg` (one of the feature's STEPS), off any machine and queue. Return True
        when the step made it wait or terminate, so that it does not go on with its route now, else False."""
        raise NotImplementedError

    def cure(self, job, ticks):
        """`job` takes a W step. Return True when the feature handles it instead of the core."""
        return False

    # Dispatching
    def priority(self, job, value):
        """The effective priority of `job` after this feature, from `value`, its value after the features before."""
        return value

    def operation_ticks(self, job, ticks):
        """All the ticks of the operation that `job` goes on with, from `ticks`, their number after the step and the
        features before (Simulator.operation_ticks): what a job gets as ticks left when it moves to the station of the
        operation or loses the progress of its operation."""
        return ticks

    def can_start(self, job, machine):
        """Whether `job` may start its operation on `machine`."""
        return True

    def machine_usable(self, machine):
        """Whether the idle `machine` can take a job in the dispatch step."""
        return True

    def order(self, queue, station):
        """For a feature rule: the jobs of the queue of `station` in rule order, from the queue in queue order."""
        raise NotImplementedError

    def victim(self, first, busy):
        """For a feature rule: the job on a machine that `first`, the first queued job in rule order, preempts, among
        the jobs `busy`, or None."""
        return None

    def reorder(self, jobs, station):
        """The queued jobs of `station` in rule order after this feature, from their order after the rule and the
        features before."""
        return jobs

    def left_out(self, job):
        """Whether the queued `job` is left out of the rule order: it then comes after every other job of its queue
        whatever the reorderings, and it must not be able to start (can_start)."""
        return False

    def preempt_victim(self, first, busy):
        """The job on a machine that `first`, the first queued job in rule order, preempts under this feature's rule,
        among `busy`, or None. The core asks the features in registry order before the rule."""
        return None

    def may_preempt(self, first, victim):
        """Whether `first` may preempt `victim`, a job on a machine, under this feature's rules. The core leaves out
        the jobs that a feature protects before the features and the rule pick a victim."""
        return True

    def pick_machine(self, job, machines):
        """The machine, among the idle `machines` that `job` can start on, that this feature picks for it, or None
        to leave the choice to the features after it and to the core."""
        return None

    def on_start(self, job, machine):
        """`job` started its operation on `machine`, after its START event."""

    def on_leave_machine(self, job, machine, how):
        """`job` left `machine`: how is FINISH, PREEMPT, TERMINATE, WAIT or a feature's word."""

    def on_queue(self, job, station, how):
        """`job` entered the queue of `station`, after its QUEUE event: how is RELEASE, MOVE, PREEMPT or a feature's
        word."""

    def queue_head(self, job, station, how):
        """Whether `job`, which is about to enter the queue of `station` (how as in on_queue), goes to its head."""
        return False

    def on_split(self, job, children):
        """`job` took an S step that created `children` (see features/split.py), after their SPLIT events and before
        any of the lots goes on."""

    def on_join(self, keeper, merged):
        """A split joined at a J step (see features/join.py): `keeper` goes on and the lots `merged` are about to
        terminate in the state MERGED."""

    def on_terminate(self, job):
        """`job` terminated, after its termination event and the core's clean-up."""

    def on_wait(self, job):
        """`job` began to wait, after its WAIT event, once it left its machine or queue."""

    def on_wake(self, job):
        """`job` woke, after its WAKE event and before it goes on."""

    def wake_instead(self, job):
        """`job` is about to wake. Return True when the feature handles it instead (the core writes no WAKE)."""
        return False

    def hold_arrival(self, job):
        """`job` was just created (its RELEASE event or the feature's event is written) and is about to move to the
        station of its first operation. Return True when the feature holds it instead (it then lets it go itself
        later, with sim.admit)."""
        return False

    def before_move(self, job, how):
        """`job` is about to move to the station of its next operation (how RELEASE for a job that was just created,
        else MOVE). The feature may change the operation it moves for."""

    def hold_move(self, job, station, how):
        """`job` is about to move to `station`, the station of its operation, with its ticks left set, before any
        transfer. Return True when the feature holds the move instead (it then lets it go on itself later, with
        sim.move(job, how, after=self))."""
        return False

    def hold_entry(self, job, station, how):
        """`job` is about to enter the queue of `station` (how as in on_queue). Return True when the feature holds it
        instead (it then puts it in the queue itself later)."""
        return False

    def hold_proceed(self, job):
        """`job`, off any machine and queue, is about to go on with its route (Simulator.proceed). Return True when
        the feature holds it instead (it then lets it go on itself later, with sim.proceed)."""
        return False

    def skips_tick(self, job, machine):
        """Whether `job`, on `machine` in the run step, is not processed this tick: nothing of the run step counts
        the tick for it."""
        return False

    def stalls(self, job, machine):
        """Whether `job`, on `machine` in the run step, is processed this tick without a tick of its operation: its
        work time, the busy time of the machine and the `ran` hooks count the tick, but its ticks left stay."""
        return False

    def before_finish(self, job, machine):
        """`job` on `machine` has no ticks left of its operation in the completion step, before its FINISH event.
        Return True when the feature handled the job instead (it is then still on the machine or the feature moved
        it); the features after it are not asked."""
        return False

    # Steps
    def on_step(self, step):
        """A point of the tick: START (before the completion step), COMPLETION, WAKE, COMMANDS and DISPATCH (after
        those steps), PRE_DISPATCH (before the dispatch step) and RUN (after the run step)."""

    def ran(self, job, machine):
        """`job` was processed during the run step on `machine`, after the core counted the tick."""

    def busy(self):
        """Whether the feature still has work that keeps the simulation going after every job terminated."""
        return False

    # Report
    def job_fields(self, job):
        """Fields the feature appends to the JOB line of `job`."""
        return ()

    def report(self):
        """Lines the feature adds to the end of the report, after the MACHINE lines."""
        return ()
