"""The specification side of an optional feature: its texts, its parameters, its changes and its part of the
workloads.

Every feature has two modules with the same name: engine/features/<name>.py holds its behaviour, and
features/<name>.py a FeatureDef subclass with the rest. The texts of a feature go into its own section and into the
core sections it extends. Texts are functions of the spec and of the feature's parameters, `p`, a dict from key to
value.
"""

import random
from typing import Dict, List, NamedTuple, Optional, Tuple

from staminabench.benchmarks.kernel_sim.spec import SimSpec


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
    POLICIES: Tuple[str, ...] = ()  # the scheduling policies it adds
    ADDED = ""  # the summary of the change that adds it, without the trailing period
    RESTRICTS_CPUS = False  # it can keep a process off some CPUs (Feature.can_run)

    # ------------------------------------------------------------------
    # Parameters and changes
    # ------------------------------------------------------------------

    def available(self, spec: SimSpec) -> bool:
        """Whether the feature can be added to `spec` (its requirements are on)."""
        return all(spec.has(name) for name in self.REQUIRES)

    def sample_params(self, spec: SimSpec, rnd: random.Random) -> Dict:
        return {}

    def param_changes(self, spec: SimSpec, p: Dict, rnd: random.Random) -> List[ParamChange]:
        """The candidate changes of its parameters in `spec`."""
        return []

    # ------------------------------------------------------------------
    # Texts
    # ------------------------------------------------------------------

    def section(self, spec: SimSpec, p: Dict) -> str:
        """The body of its own section."""
        raise NotImplementedError

    def commands(self, spec: SimSpec, p: Dict) -> List[str]:
        """Bullets of the Workload file section for its commands: syntax and meaning."""
        return []

    def spawn_keys(self, spec: SimSpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of SPAWN commands: (syntax such as `dev=<device>`, sentence on the key)."""
        return []

    def workload_notes(self, spec: SimSpec, p: Dict) -> List[str]:
        """Sentences of the Workload file section on what its commands and instructions can hold."""
        return []

    def events(self, spec: SimSpec, p: Dict) -> List[Event]:
        return []

    def instructions(self, spec: SimSpec, p: Dict) -> List[str]:
        """Bullets of the Instructions section for its instructions."""
        return []

    def block_reasons(self, spec: SimSpec, p: Dict) -> List[Tuple[str, str]]:
        """(reason, the cause) of the BLOCK reasons it adds."""
        return []

    def states(self, spec: SimSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the process states it adds."""
        return []

    def ready_entries(self, spec: SimSpec, p: Dict) -> List[str]:
        """Phrases of the Ready queue section on when else a process enters the ready queue, such as `when an F
        instruction creates it`."""
        return []

    def ready_exits(self, spec: SimSpec, p: Dict) -> List[str]:
        """Phrases of the Ready queue section on when else a process leaves the ready queue, such as `when it is
        stopped`."""
        return []

    def head_entries(self, spec: SimSpec, p: Dict) -> List[str]:
        """Noun phrases of the processes that enter the ready queue at its head, such as `a child that an F
        instruction creates`."""
        return []

    def wake_rules(self, spec: SimSpec, p: Dict) -> List[str]:
        """Sentences on what happens instead of a wakeup in some cases, in the order in which the rules apply (see
        Feature.wake_instead). They go to the Processes section."""
        return []

    def order_rules(self, spec: SimSpec, p: Dict) -> List[str]:
        """Sentences on how it changes the policy order or the preemption of every policy (see Feature.reorder and
        Feature.preempt_victim). They go to the end of the Scheduling policy section."""
        return []

    def slice_keepers(self, spec: SimSpec, p: Dict) -> List[str]:
        """Noun phrases of the processes that keep their time slice until they are next dispatched because of this
        feature, such as `a process whose CPU went offline (see CPU hotplug)`."""
        return []

    def slice_losers(self, spec: SimSpec, p: Dict) -> List[str]:
        """Clauses of the events of this feature after which a process that was to keep its time slice starts a new
        one, such as `it is stopped in between (see Stopping and continuing)`."""
        return []

    def adds_preemption(self, spec: SimSpec, p: Dict) -> bool:
        """Whether it lets a ready process preempt a running one also under a policy that does not preempt."""
        return False

    def priority_rule(self, spec: SimSpec, p: Dict) -> Optional[str]:
        """A sentence on how it changes the effective priority, or None."""
        return None

    def policy_text(self, spec: SimSpec, p: Dict) -> str:
        """For a feature with policies: the text of the Scheduling policy section when one of them is in force."""
        raise NotImplementedError

    def policy_summary(self, spec: SimSpec, p: Dict, policy: str) -> str:
        """For a feature with policies: one sentence that names the policy, for its section."""
        raise NotImplementedError

    def preempts(self, spec: SimSpec) -> bool:
        return False

    def sliced(self, spec: SimSpec) -> bool:
        return True

    def uses_core_slice(self, spec: SimSpec) -> bool:
        """For a feature with policies: whether the policy in force takes its time slice from the core setting
        `slice`."""
        return False

    def termination(self, spec: SimSpec, p: Dict) -> List[str]:
        """Sentences of the Termination section on what happens to its state when a process terminates."""
        return []

    def proc_fields(self, spec: SimSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to PROC lines, in order: `<field>` and its meaning."""
        return []

    def report_lines(self, spec: SimSpec, p: Dict) -> List[str]:
        """Descriptions of the lines it adds to the end of the report."""
        return []

    def step_notes(self, spec: SimSpec, p: Dict) -> Dict[str, List[str]]:
        """Sentences it adds to steps of the Ticks section, by step: START, COMPLETION, END, WAKE, COMMANDS,
        DISPATCH, RUN."""
        return {}

    # ------------------------------------------------------------------
    # Workloads
    # ------------------------------------------------------------------

    def shape_program(self, gen, p: Dict, prog: List[str], focus: bool) -> List[str]:
        """The program of a new process after this feature: it may put its instructions between C instructions."""
        return prog

    def spawn_fields(self, gen, p: Dict, name: str, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the SPAWN command of process `name`."""
        return []

    def extra_commands(self, gen, p: Dict, focus: bool) -> List[Tuple[int, str]]:
        """(tick, line) of its commands in a workload, once every SPAWN command is known (gen.spawns)."""
        return []
