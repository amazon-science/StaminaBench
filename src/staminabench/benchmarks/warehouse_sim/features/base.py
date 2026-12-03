"""The specification side of an optional feature: its texts, its parameters, its changes and its part of the
workloads.

Every feature has two modules with the same name: engine/features/<name>.py holds its behaviour, and
features/<name>.py a FeatureDef subclass with the rest. The texts of a feature go into its own section and into the
core sections it extends. Texts are functions of the spec and of the feature's parameters, `p`, a dict from key to
value.
"""

import random
from typing import Dict, List, NamedTuple, Tuple

from staminabench.benchmarks.warehouse_sim.spec import WarehouseSpec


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
    POLICIES: Tuple[str, ...] = ()  # the allocation policies it adds
    LOT_POLICIES: Tuple[str, ...] = ()  # the lot policies it adds
    ADDED = ""  # the summary of the change that adds it, without the trailing period
    RESTRICTS_ORDERS = False  # it can keep an open order that needs units out of the allocation step (takes_part)
    RESTRICTS_LOTS = False  # it can keep a line from taking units of a lot with free units (usable, offer)
    RESTRICTS_PICKERS = False  # it can keep an idle picker from taking a waiting task (can_take, takes_tasks)
    RESTRICTS_SHIPPING = False  # it can keep an order from shipping when the core would ship it (can_ship)
    ORDERS_LINES = False  # it changes the order in which the lines of an order are allocated (line_order)

    # ------------------------------------------------------------------
    # Parameters and changes
    # ------------------------------------------------------------------

    def available(self, spec: WarehouseSpec) -> bool:
        """Whether the feature can be added to `spec` (its requirements are on)."""
        return all(spec.has(name) for name in self.REQUIRES)

    def sample_params(self, spec: WarehouseSpec, rnd: random.Random) -> Dict:
        return {}

    def param_changes(self, spec: WarehouseSpec, p: Dict, rnd: random.Random) -> List[ParamChange]:
        """The candidate changes of its parameters in `spec`."""
        return []

    # ------------------------------------------------------------------
    # Texts
    # ------------------------------------------------------------------

    def section(self, spec: WarehouseSpec, p: Dict) -> str:
        """The body of its own section."""
        raise NotImplementedError

    def commands(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Bullets of the Workload file section for its commands: syntax and meaning."""
        return []

    def order_keys(self, spec: WarehouseSpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of ORDER commands: (syntax such as `due=<tick>`, sentence on the key)."""
        return []

    def receive_keys(self, spec: WarehouseSpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of RECEIVE commands: (syntax such as `exp=<tick>`, sentence on the key)."""
        return []

    def workload_notes(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences of the Workload file section on what its commands and keys can hold."""
        return []

    def events(self, spec: WarehouseSpec, p: Dict) -> List[Event]:
        return []

    def states(self, spec: WarehouseSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the order states it adds."""
        return []

    def order_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences of the Orders section, such as how else the units of a line change."""
        return []

    def termination(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences of the clean-up of an order that terminates in a state other than SHIPPED (in the Orders
        section)."""
        return []

    def stock_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences of the Stock section: how else lots are created and their units change."""
        return []

    def alloc_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences on how it changes the allocation step for every policy: which orders take part, their order,
        the order of their lines (see Feature.takes_part, Feature.order_order, Feature.line_order). They go to the
        end of the first part of the Allocation section."""
        return []

    def policy_text(self, spec: WarehouseSpec, p: Dict) -> str:
        """For a feature with allocation policies: the paragraph of the Allocation section on the policy in force."""
        raise NotImplementedError

    def policy_summary(self, spec: WarehouseSpec, p: Dict, policy: str) -> str:
        """For a feature with allocation policies: one sentence that names the policy, for its section."""
        raise NotImplementedError

    def lot_policy_text(self, spec: WarehouseSpec, p: Dict) -> str:
        """For a feature with lot policies: the paragraph of the Allocation section on the lot policy in force."""
        raise NotImplementedError

    def lot_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences on which lots a line can take units from and how many (see Feature.usable and Feature.offer).
        They go after the lot policy in the Allocation section."""
        return []

    def picker_states(self, spec: WarehouseSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the picker states it adds."""
        return []

    def task_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences on which waiting task an idle picker takes (see Feature.task_order, Feature.can_take and
        Feature.takes_tasks). They go after the task order in the Picking section."""
        return []

    def pick_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences on how long a picker takes to pick a task and what else happens when it begins or finishes one
        (see Feature.pick_ticks, Feature.on_pick and Feature.on_picked)."""
        return []

    def ship_rules(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Sentences on when an order ships and what it ships (see Feature.can_ship and Feature.ship_units)."""
        return []

    def ship_order_text(self, spec: WarehouseSpec, p: Dict) -> str:
        """For a feature that changes the order in which the shipping step takes the orders (see
        Feature.ship_order): the words that give that order, which follow "takes the orders in the state `OPEN`" in
        the Shipping section; "" when it keeps the order of their numbers."""
        return ""

    def step_notes(self, spec: WarehouseSpec, p: Dict) -> Dict[str, List[str]]:
        """Sentences it adds to steps of the Ticks section, by step: START (before step 1), END, COMPLETION,
        COMMANDS, ALLOCATION, PICKING, SHIPPING, TALLY."""
        return {}

    def order_report_fields(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to ORDER lines of the report, in order: `<field>` and its
        meaning."""
        return []

    def item_report_fields(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to ITEM lines of the report, in order."""
        return []

    def picker_report_fields(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to PICKER lines of the report, in order."""
        return []

    def report_lines(self, spec: WarehouseSpec, p: Dict) -> List[str]:
        """Descriptions of the lines it adds to the end of the report."""
        return []

    # ------------------------------------------------------------------
    # Workloads
    # ------------------------------------------------------------------

    def order_tokens(self, gen, p: Dict, order, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the ORDER command of `order` (a sessions.OrderCmd; gen.orders holds the
        orders so far, this one last)."""
        return []

    def receive_tokens(self, gen, p: Dict, receipt, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the RECEIVE command of `receipt` (a sessions.ReceiveCmd)."""
        return []

    def extra_commands(self, gen, p: Dict, focus: bool) -> List[Tuple[int, str]]:
        """(tick, line) of its commands in a workload, once every ORDER and RECEIVE command is known (gen.orders,
        gen.receipts)."""
        return []

    def shape(self, gen, p: Dict, focus: bool) -> None:
        """Change the orders and receipts of the workload before their lines are written, such as more urgent
        orders."""
