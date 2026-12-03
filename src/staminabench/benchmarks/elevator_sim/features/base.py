"""The specification side of an optional feature: its texts, its parameters, its changes and its part of the
workloads.

Every feature has two modules with the same name: engine/features/<name>.py holds its behaviour, and
features/<name>.py a FeatureDef subclass with the rest. The texts of a feature go into its own section and into the
core sections it extends. Texts are functions of the spec and of the feature's parameters, `p`, a dict from key to
value.
"""

import random
from typing import Dict, List, NamedTuple, Optional, Tuple

from staminabench.benchmarks.elevator_sim.spec import ElevatorSpec


class Event(NamedTuple):
    name: str
    fields: str
    meaning: str


# The terminal state LEFT, which several features share: they must all use this tuple, so that the state is listed
# once in the Passengers section.
LEFT_STATE = ("LEFT", "it left without reaching its destination")


class ParamChange(NamedTuple):
    """A change of one parameter of a feature: its key, its new value and the summary of the change."""
    key: str
    value: object
    summary: str


class FeatureDef:
    NAME = ""
    TITLE = ""  # the title of its section
    REQUIRES: Tuple[str, ...] = ()  # features that must be on before this one is added
    POLICIES: Tuple[str, ...] = ()  # the dispatch policies it adds
    ADDED = ""  # the summary of the change that adds it, without the trailing period
    RESTRICTS_CARS = False  # it can keep a car from taking a hall call (Feature.eligible)
    RESTRICTS_BOARDING = False  # it can keep a waiting passenger from boarding an open car (Feature.can_board)
    CROWDS = False  # a workload in its focus creates as many passengers as one in the focus "crowd"

    # ------------------------------------------------------------------
    # Parameters and changes
    # ------------------------------------------------------------------

    def available(self, spec: ElevatorSpec) -> bool:
        """Whether the feature can be added to `spec` (its requirements are on)."""
        return all(spec.has(name) for name in self.REQUIRES)

    def sample_params(self, spec: ElevatorSpec, rnd: random.Random) -> Dict:
        return {}

    def param_changes(self, spec: ElevatorSpec, p: Dict, rnd: random.Random) -> List[ParamChange]:
        """The candidate changes of its parameters in `spec`."""
        return []

    # ------------------------------------------------------------------
    # Texts
    # ------------------------------------------------------------------

    def section(self, spec: ElevatorSpec, p: Dict) -> str:
        """The body of its own section."""
        raise NotImplementedError

    def commands(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Bullets of the Workload file section for its commands: syntax and meaning."""
        return []

    def call_keys(self, spec: ElevatorSpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of CALL commands: (syntax such as `kg=<weight>`, sentence on the key)."""
        return []

    def workload_notes(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences of the Workload file section on what its commands and keys can hold."""
        return []

    def events(self, spec: ElevatorSpec, p: Dict) -> List[Event]:
        return []

    def states(self, spec: ElevatorSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the passenger states it adds."""
        return []

    def car_states(self, spec: ElevatorSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the car states it adds."""
        return []

    def passenger_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences of the Passengers section, such as when else a passenger begins to wait."""
        return []

    def call_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences of the Hall calls section: which waiting passengers count in a call, when else a call loses its
        car (see Feature.counts_in_call and Feature.on_unassign)."""
        return []

    def order_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on how it changes the assignment step for every policy: the order of the calls, the cars that
        can take a call (see Feature.call_order and Feature.eligible). They go to the end of the Dispatch policy
        section."""
        return []

    def policy_text(self, spec: ElevatorSpec, p: Dict) -> str:
        """For a feature with policies: the text of the Dispatch policy section on the policy in force."""
        raise NotImplementedError

    def policy_summary(self, spec: ElevatorSpec, p: Dict, policy: str) -> str:
        """For a feature with policies: one sentence that names the policy, for its section."""
        raise NotImplementedError

    def stop_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on how it changes whether a moving car stops at the floor it reaches (see Feature.passes and
        Feature.stop_reason). They go after the reasons to stop in the Cars section."""
        return []

    def stops_text(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Noun phrases of the floors it adds to the stops of a car (see Feature.targets), such as `the floor that
        its parking sends it to`."""
        return []

    def travel_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on how it changes the ticks that a car takes to travel to the next floor."""
        return []

    def door_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on how it changes the open ticks of a car and when its door closes."""
        return []

    def open_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on what else happens when a car opens (after the ALIGHT events, see Feature.on_open)."""
        return []

    def boarding_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on how it changes who boards an open car and in what order (see Feature.can_board,
        Feature.fits and Feature.board_order)."""
        return []

    def alight_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on how it changes who alights and what a passenger does when it alights (see Feature.alights
        and Feature.arrive_instead)."""
        return []

    def departure_rules(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences on what an idle car does in the departure step instead of the core's choice (see
        Feature.depart_instead), in registry order; they come before the core's choice."""
        return []

    def termination(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Sentences of the clean-up of a passenger that terminates (in the Passengers section)."""
        return []

    def step_notes(self, spec: ElevatorSpec, p: Dict) -> Dict[str, List[str]]:
        """Sentences it adds to steps of the Ticks section, by step: START (before step 1), END, MOTION, COMMANDS,
        ASSIGNMENT, DOORS, DEPARTURE, TALLY."""
        return {}

    def passenger_fields(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to PASSENGER lines, in order: `<field>` and its meaning."""
        return []

    def car_fields(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to CAR lines, in order: `<field>` and its meaning."""
        return []

    def report_lines(self, spec: ElevatorSpec, p: Dict) -> List[str]:
        """Descriptions of the lines it adds to the end of the report."""
        return []

    # ------------------------------------------------------------------
    # Workloads
    # ------------------------------------------------------------------

    def call_fields(self, gen, p: Dict, name: str, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the CALL command of passenger `name` (gen.calls holds the calls so far,
        this one last)."""
        return []

    def extra_commands(self, gen, p: Dict, focus: bool) -> List[Tuple[int, str]]:
        """(tick, line) of its commands in a workload, once every CALL command is known (gen.calls)."""
        return []

    def shape_calls(self, gen, p: Dict, focus: bool) -> None:
        """Change the trips of the workload before the CALL lines are written (gen.calls: [Call]), such as more
        trips from the lobby."""
