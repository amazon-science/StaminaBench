"""The specification side of an optional feature: its texts, its parameters, its changes and its part of the
workloads.

Every feature has two modules with the same name: engine/features/<name>.py holds its behaviour, and
features/<name>.py a FeatureDef subclass with the rest. The texts of a feature go into its own section and into the
core sections it extends. Texts are functions of the spec and of the feature's parameters, `p`, a dict from key to
value.
"""

import random
from typing import Dict, List, NamedTuple, Tuple

from staminabench.benchmarks.router_sim.spec import RouterSpec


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
    DROPS: Tuple[str, ...] = ()  # the drop rules it adds
    LOOKUPS: Tuple[str, ...] = ()  # the lookup rules it adds
    ADDED = ""  # the summary of the change that adds it, without the trailing period
    RESTRICTS_FORWARDING = False  # it can keep a waiting packet out of the forwarding step (forwardable)
    RESTRICTS_ROUTES = False  # it can keep a packet from taking a route that matches it (usable_route)
    RESTRICTS_PORTS = False  # it can keep an idle port from sending a queued packet (sends, can_send)
    TAKES_CARE = False  # before the route lookup, it can take care of a packet without dropping it

    # ------------------------------------------------------------------
    # Parameters and changes
    # ------------------------------------------------------------------

    def available(self, spec: RouterSpec) -> bool:
        """Whether the feature can be added to `spec` (its requirements are on)."""
        return all(spec.has(name) for name in self.REQUIRES)

    def sample_params(self, spec: RouterSpec, rnd: random.Random) -> Dict:
        return {}

    def param_changes(self, spec: RouterSpec, p: Dict, rnd: random.Random) -> List[ParamChange]:
        """The candidate changes of its parameters in `spec`."""
        return []

    # ------------------------------------------------------------------
    # Texts
    # ------------------------------------------------------------------

    def section(self, spec: RouterSpec, p: Dict) -> str:
        """The body of its own section."""
        raise NotImplementedError

    def commands(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Bullets of the Workload file section for its commands: syntax and meaning."""
        return []

    def packet_keys(self, spec: RouterSpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of PACKET commands: (syntax such as `ttl=<number>`, sentence on the key)."""
        return []

    def route_keys(self, spec: RouterSpec, p: Dict) -> List[Tuple[str, str]]:
        """Optional keys of ROUTE commands: (syntax such as `metric=<number>`, sentence on the key)."""
        return []

    def workload_notes(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences of the Workload file section on what its commands and keys can hold."""
        return []

    def events(self, spec: RouterSpec, p: Dict) -> List[Event]:
        return []

    def states(self, spec: RouterSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the packet states it adds."""
        return []

    def packet_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences of the Packets section, such as how else packets are created or dropped."""
        return []

    def drop_reasons(self, spec: RouterSpec, p: Dict) -> List[Tuple[str, str]]:
        """(reason, sentence on when it is written) of the drop reasons it adds, for the Packets section."""
        return []

    def route_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences of the Routes section: how else routes are created or changed, and which routes a packet may
        take (see Feature.usable_route). They go before the lookup rule."""
        return []

    def lookup_text(self, spec: RouterSpec, p: Dict) -> str:
        """For a feature with lookup rules: the sentence of the Routes section on the lookup rule in force."""
        raise NotImplementedError

    def forward_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences of the Forwarding section on which waiting packets the forwarding step takes, in what order and
        how many (see Feature.forwardable, ingress_order, ingress_first, fwd_slots), and on what happens to a packet
        that it takes before its route is looked up (see Feature.forward_instead)."""
        return []

    def out_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences of the Forwarding section on what happens once the route of a packet is found: its out port
        (see Feature.out_port)."""
        return []

    def queue_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences of the Queues section on the room of a queue and on packets that a queue refuses before its
        room is checked (see Feature.room and Feature.refuse)."""
        return []

    def fit_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Conditions that a packet must meet, besides its size being at most the room, to fit a queue (see
        Feature.fits), as clauses such as "the queue holds fewer packets than its limit (see Packet limits)". The
        Queues section joins them into its definition of a packet that fits."""
        return []

    def drop_text(self, spec: RouterSpec, p: Dict) -> str:
        """For a feature with drop rules: the paragraph of the Queues section on the drop rule in force."""
        raise NotImplementedError

    def policy_text(self, spec: RouterSpec, p: Dict) -> str:
        """For a feature with scheduling policies: the paragraph of the Sending section on the policy in force."""
        raise NotImplementedError

    def port_states(self, spec: RouterSpec, p: Dict) -> List[Tuple[str, str]]:
        """(state, meaning) of the port states it adds."""
        return []

    def send_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences on which queued packet an idle port sends (see Feature.sends, can_send, send_order and
        send_first). They go after the scheduling policy in the Sending section."""
        return []

    def transmit_rules(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Sentences on how long a port takes to send a packet and what else happens when it begins or finishes one
        (see Feature.send_ticks, on_send and on_sent)."""
        return []

    def step_notes(self, spec: RouterSpec, p: Dict) -> Dict[str, List[str]]:
        """Sentences it adds to steps of the Ticks section, by step: START (before step 1), END, TRANSMISSION,
        COMMANDS, FORWARDING, SENDING, TALLY."""
        return {}

    def packet_report_fields(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to PACKET lines of the report, in order: `<field>` and its
        meaning."""
        return []

    def port_report_fields(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to PORT lines of the report, in order."""
        return []

    def route_report_fields(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Descriptions of the fields it appends to ROUTE lines of the report, in order."""
        return []

    def report_lines(self, spec: RouterSpec, p: Dict) -> List[str]:
        """Descriptions of the lines it adds to the end of the report."""
        return []

    # ------------------------------------------------------------------
    # Workloads
    # ------------------------------------------------------------------

    def packet_tokens(self, gen, p: Dict, packet, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the PACKET command of `packet` (a sessions.PacketCmd)."""
        return []

    def route_tokens(self, gen, p: Dict, route, focus: bool) -> List[str]:
        """`key=value` tokens it adds to the ROUTE command of `route` (a sessions.RouteCmd)."""
        return []

    def extra_commands(self, gen, p: Dict, focus: bool) -> List[Tuple[int, str]]:
        """(tick, line) of its commands in a workload, once every PACKET and ROUTE command is known (gen.packets,
        gen.routes)."""
        return []

    def shape(self, gen, p: Dict, focus: bool) -> None:
        """Change the packets and routes of the workload before their lines are written, such as more urgent
        packets."""
