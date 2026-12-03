"""The specification side of an optional feature: its texts, its parameters, its changes and its part of the
workloads.

Every feature has two modules with the same name: engine/features/<name>.py holds its behaviour, and
features/<name>.py a FeatureDef subclass with the rest. The texts of a feature go into its own section and into the
core sections it extends. Texts are functions of the spec and of the feature's parameters, `p`, a dict from key to
value.
"""

import random
from typing import Dict, List, NamedTuple, Optional, Tuple

from staminabench.benchmarks.factory_sim.spec import FactorySpec


class Event(NamedTuple):
    name: str
    fields: str
    meaning: str


class ParamChange(NamedTuple):
    """A change of one parameter of a feature: its key, its new value and the summary of the change."""
    key: str
    value: object
    summary: str


class FeatureDef:
    NAME = ""
    TITLE = ""  # the title of its section
    REQUIRES: Tuple[str, ...] = ()  # features that must be on before this one is added
    RULES: Tuple[str, ...] = ()  # the dispatching rules it adds
    ADDED = ""  # the summary of the change that adds it, without the trailing period
    RESTRICTS_MACHINES = False  # it can keep a job off some machines (Feature.can_start)
    CROWDS = False  # a workload in its focus releases as many jobs as one in the focus "crowd"

    # ------------------------------------------------------------------
    # Parameters and changes
    # ------------------------------------------------------------------

    def available(self, spec: FactorySpec) -> bool:
        """Whether the feature can be added to `spec` (its requirements are on)."""
        return all(spec.has(name) for name in self.REQUIRES)

    def sample_params(self, spec: FactorySpec, rnd: random.Random) -> Dict:
        return {}

    def param_changes(self, spec: FactorySpec, p: Dict, rnd: random.Random) -> List[ParamChange]:
        """The candidate changes of its parameters in `spec`."""
        return []

    # ------------------------------------------------------------------
    # Texts
    # ------------------------------------------------------------------

    def section(self, spec: FactorySpec, p: Dict) -> str:
        """The body of its own section."""
        raise NotImplementedError

    def commands(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Bullets of the Workload file section for its commands: syntax and meaning."""
        return []

    def release_keys(self, spec: FactorySpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of RELEASE commands: (syntax such as `fam=<family>`, sentence on the key)."""
        return []

    def workload_notes(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences of the Workload file section on what its commands and steps can hold."""
        return []

    def events(self, spec: FactorySpec, p: Dict) -> List[Event]:
        return []

    def steps(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Bullets of the Routes section for its route steps."""
        return []

    def wait_reasons(self, spec: FactorySpec, p: Dict) -> List[Tuple[str, str]]:
        """(reason, the cause) of the WAIT reasons it adds."""
        return []

    def states(self, spec: FactorySpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the job states it adds."""
        return []

    def queue_entries(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Phrases of the Queues section on when else a job enters a queue, such as `when its machine breaks down`."""
        return []

    def queue_exits(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Phrases of the Queues section on when else a job leaves its queue, such as `when it is held`."""
        return []

    def head_entries(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Noun phrases of the jobs that enter a queue at its head, such as `a job whose machine broke down`."""
        return []

    def wake_rules(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences on what happens instead of a wakeup in some cases, in the order in which the rules apply (see
        Feature.wake_instead). They go to the Jobs section."""
        return []

    def order_rules(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences on how it changes the rule order or the preemption of every rule (see Feature.reorder and
        Feature.preempt_victim). They go to the end of the Dispatching rule section."""
        return []

    def adds_preemption(self, spec: FactorySpec, p: Dict) -> bool:
        """Whether it lets a queued job preempt a job on a machine also under a rule that does not preempt."""
        return False

    def priority_rule(self, spec: FactorySpec, p: Dict) -> Optional[str]:
        """A sentence on how it changes the effective priority, or None."""
        return None

    def rule_text(self, spec: FactorySpec, p: Dict) -> str:
        """For a feature with rules: the text of the Dispatching rule section when one of them is in force."""
        raise NotImplementedError

    def rule_summary(self, spec: FactorySpec, p: Dict, rule: str) -> str:
        """For a feature with rules: one sentence that names the rule, for its section."""
        raise NotImplementedError

    def preempts(self, spec: FactorySpec) -> bool:
        """For a feature with rules: whether the rule in force preempts."""
        return False

    def machine_rules(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences on how it changes the choice of the machine on which a job starts (see Feature.pick_machine),
        in registry order; they come before the core's choice in the dispatch step."""
        return []

    def termination(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences of the Termination section on what happens to its state when a job terminates."""
        return []

    def finish_exceptions(self, spec: FactorySpec, p: Dict) -> List[str]:
        """The jobs, each with its `(see <section>)`, for which its section changes the rule of the Termination
        section that a job finishes its route with `DONE` right after the `FINISH` event of its last operation."""
        return []

    def job_fields(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to JOB lines, in order: `<field>` and its meaning."""
        return []

    def report_lines(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Descriptions of the lines it adds to the end of the report."""
        return []

    def move_rules(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences of the Routes section on how it changes a move to the station of an operation (see
        Feature.before_move and Feature.hold_move), after the core's rule of the move, in registry order."""
        return []

    def transfer_rule(self, spec: FactorySpec, p: Dict) -> Optional[str]:
        """A sentence, starting with `Otherwise`, that replaces the core's transfer in Routes for a move to another
        station by a job that has started an operation, or None. Such a move must still end with a wait for the move
        (`WAIT <job> MOVE`) whose wakeup puts the job in the queue of the station it moved to."""
        return None

    def step_notes(self, spec: FactorySpec, p: Dict) -> Dict[str, List[str]]:
        """Sentences it adds to steps of the Ticks section, by step: START, FINISH (what happens at a machine in the
        completion step, before the notes of COMPLETION), COMPLETION, END, WAKE, COMMANDS, DISPATCH, RUN."""
        return {}

    def cure_notes(self, spec: FactorySpec, p: Dict) -> List[str]:
        """Sentences it adds to the bullet of the W step in the Routes section (see Feature.cure)."""
        return []

    # ------------------------------------------------------------------
    # Workloads
    # ------------------------------------------------------------------

    def shape_route(self, gen, p: Dict, route: List[str], focus: bool) -> List[str]:
        """The route of a new job after this feature: it may put its steps between two operations."""
        return route

    def release_fields(self, gen, p: Dict, name: str, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the RELEASE command of job `name`."""
        return []

    def extra_commands(self, gen, p: Dict, focus: bool) -> List[Tuple[int, str]]:
        """(tick, line) of its commands in a workload, once every RELEASE command is known (gen.releases)."""
        return []
