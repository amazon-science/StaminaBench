"""Spec -> the natural-language specification, as an ordered list of sections.

The core sections come first, in a fixed order, then one section per feature in registry order. Features extend the
core sections through the hooks of FeatureDef. A turn message gives the full new text of every section whose text
changed (changes.describe_turn), so every rule lives in exactly one section and no section quotes another.
"""

from typing import List, Tuple

from staminabench.benchmarks.router_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.router_sim.features import active, drop_owner, lookup_owner, policy_owner
from staminabench.benchmarks.router_sim.spec import CORE_DROPS, CORE_LOOKUPS, CORE_POLICIES, RouterSpec
from staminabench.benchmarks.router_sim.texts import (and_list, bytes_text, packets_text, quoted,  # noqa: F401
                                                      ticks_text)

NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}


def intro(spec: RouterSpec) -> str:
    return (f"# The router {spec.title}\n\n"
            f"You are building the simulator of {spec.title}, a router whose ports receive packets, which finds the "
            "route of each packet, puts the packet in the queue of the port that the route names, and has each port "
            "send the packets of its queue. The simulator is a command-line program. It reads a workload file, "
            "simulates the router tick by tick, and writes an event log followed by an end-of-run report to standard "
            "output. All times, sizes and amounts are integers. Every rule below is part of the specification and is "
            "tested.")


def notes_of(spec: RouterSpec, step: str) -> List[str]:
    """The notes of the features on a step, in registry order, but for a note that begins with "First," (a hook that
    runs before the step), which comes before the others."""
    notes = [n for d, p in active(spec) for n in d.step_notes(spec, p).get(step, [])]
    return sorted(notes, key=lambda n: not n.startswith("First,"))


def joined(text: str, notes: List[str]) -> str:
    if sum(n.startswith("First,") for n in notes) > 1:
        notes = notes + ["The things that the sentences beginning with \"First,\" describe happen before the rest of "
                         "the step, one after another, in the order of those sentences."]
    return " ".join([text] + notes)


def numbered(items: List[str]) -> str:
    return "\n".join(f"{n}. {item}" for n, item in enumerate(items, 1))


def collect(spec: RouterSpec, hook: str) -> List:
    return [s for d, p in active(spec) for s in getattr(d, hook)(spec, p)]


def restricts(spec: RouterSpec, flag: str) -> bool:
    return any(getattr(d, flag) for d, _ in active(spec))


def send_ticks_formula(spec: RouterSpec) -> str:
    return f"the size of the packet divided by {spec.rate}, rounded up"


# ----------------------------------------------------------------------
# Core sections
# ----------------------------------------------------------------------

def router(spec: RouterSpec) -> str:
    names = list(spec.port_names())
    return (f"The router has {NUMBER_WORDS[len(names)]} ports, {and_list(names)}, and the port order is "
            f"{', '.join(names)}. Each port receives packets from its link and sends packets on it. A port sends "
            f"{spec.rate} bytes per tick. At tick 0 the router has no route and no packet, and every port is "
            "`IDLE`.\n\n"
            "Time is counted in ticks, numbered from 0. Tick t is the time from t to t+1. The sizes of packets are "
            "counted in bytes.\n\n"
            "An address is written as four numbers from 0 to 255 separated by dots, such as `10.1.2.3`. The value of "
            "the address a.b.c.d is a × 16777216 + b × 65536 + c × 256 + d, a number of 32 bits, and the first bit "
            "of the address is the highest bit of that number. A network is written as an address, a slash and a "
            "length from 0 to 32, such as `10.1.0.0/16`. An address matches a network when its first bits, as many "
            "as the length of the network, equal the first bits of the address of the network. Every address "
            "matches a network of length 0. Two networks are the same when their addresses and their lengths are "
            "the same.")


def workload(spec: RouterSpec) -> str:
    pkeys = collect(spec, "packet_keys")
    rkeys = collect(spec, "route_keys")
    packet = ("`PACKET at=<tick> in=<port> src=<address> dst=<address> size=<bytes> prio=<prio>"
              + "".join(f" [{s}]" for s, _ in pkeys)
              + "`: a packet of `size` bytes from the source address `src` to the destination address `dst` arrives "
                "on the port `in` (see Packets).")
    route = ("`ROUTE at=<tick> net=<network> port=<port>" + "".join(f" [{s}]" for s, _ in rkeys)
             + "`: the route to the network goes to the port (see Routes).")
    end = "`END at=<tick>`: the simulation ends at that tick (see Ticks)."
    bullets = [packet, route] + collect(spec, "commands") + [end]
    return "\n".join([
        "Each line of the workload file is one command, and the file has no blank lines. A line consists of tokens "
        "separated by single spaces. The first token is the command name, and every other token is a `key=value` "
        "pair. The pairs can come in any order, and no key appears twice in a line. Numbers are non-negative "
        "integers written in decimal, without leading zeros. Every command has the key `at`, the tick at which it "
        "takes effect. The lines are sorted by `at`, and lines with the same `at` take effect in file order (see "
        "Ticks).",
        "",
        *[f"- {b}" for b in bullets],
        "",
        " ".join([
            "Workload files are well formed. Every command has the keys shown without brackets. A port is written as "
            "`P` followed by a number from 1 to 4, such as `P2`, and it may name a port that the router lacks. "
            "Addresses and networks are written as the Router section says, and in the network of a ROUTE command "
            "every bit of the address after the first bits, as many as its length, is 0. The `size` of a PACKET "
            "command is 1 or more, and its `prio` is 1, 2 or 3. The last line of the file is the END command, and "
            "its `at` is larger than the `at` of every other command."]
            + [s for _, s in pkeys] + [s for _, s in rkeys] + collect(spec, "workload_notes")),
    ])


def output(spec: RouterSpec) -> str:
    rows = [
        ("ARRIVE", "packet, port, address, size", "The packet arrived on the port. The address is its destination "
                                                  "address and the size its size."),
        ("DROP", "packet, reason", "The router dropped the packet, for the reason given (see Packets)."),
        ("ROUTE_SET", "network, port", "A ROUTE command made the route to the network go to the port."),
        ("ROUTE_FAILED", "network", "A ROUTE command named a port that the router lacks."),
        ("FORWARD", "packet, port", "The packet entered the queue of the port."),
        ("SEND", "port, packet", "The port began to send the packet."),
        ("SENT", "port, packet", "The port finished sending the packet."),
    ]
    for e in collect(spec, "events"):
        same = [k for k, r in enumerate(rows) if r[0] == e[0]]
        if not same:
            rows.append(tuple(e))
        elif e[2] not in rows[same[0]][2]:  # a feature that writes an event of another section adds its meaning
            rows[same[0]] = (e[0], rows[same[0]][1], rows[same[0]][2] + " " + e[2])
    table = "\n".join(f"| `{name}` | {fields} | {meaning} |" for name, fields, meaning in rows)
    return "\n".join([
        "The simulator writes one line per event to standard output, in the order in which the events happen. An "
        "event line starts with the tick at which the event happened, followed by the event name and its fields, "
        "all separated by single spaces. A packet is written as `#` followed by its number, such as `#7`, a port as "
        "its name, such as `P2`, and addresses and networks as the Router section says. After the events, the "
        "simulator writes the end-of-run report (see Report). Nothing else is written.",
        "",
        "| Event | Fields | Meaning |",
        "|---|---|---|",
        table,
        "",
        "For example, `7 SEND P2 #4` says that port P2 began to send packet #4 at tick 7.",
    ])


def terminal_states(spec: RouterSpec) -> List[str]:
    states = [s for s, _ in collect(spec, "states")]
    return ["`SENT`", "`DROPPED`"] + [f"`{s}`" for s in FEATURE_TERMINALS if s in states]


def packets(spec: RouterSpec) -> str:
    states = [("WAITING", "it waits in the ingress queue for the forwarding step (see Forwarding)"),
              ("QUEUED", "it is in the queue of a port (see Queues)"),
              ("SENDING", "a port is sending it (see Sending)"),
              ("SENT", "a port sent it"),
              ("DROPPED", "the router dropped it")]
    for name, meaning in collect(spec, "states"):
        if name not in [n for n, _ in states]:
            states.append((name, meaning))
    reasons = [("NOPORT", "the router lacks the in port of the packet (see below)"),
               ("NOROUTE", "the packet has no route (see Forwarding)"),
               ("FULL", "it did not fit the queue of its out port (see Queues)" if collect(spec, "fit_rules")
                else "the queue of its out port had no room for it (see Queues)"),
               ("PUSHED", "it was dropped from its queue to make room for another packet (see Queues)")]
    for name, meaning in collect(spec, "drop_reasons"):
        if name not in [n for n, _ in reasons]:
            reasons.append((name, meaning))
    return "\n".join([
        "A packet has a number, an in port, a source address, a destination address, a size and a priority. A "
        "packet that a PACKET command creates gets them from the command: its in port is the port `in`, the port it "
        "arrived on, and its priority is the value of `prio`. Priority 1 is the most urgent, then 2, then 3. Packets "
        "are numbered in the order in which they are created: the first packet of the run is #1, the next one #2, "
        "and so on.",
        "",
        "At every moment after it is created, a packet is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        f"A packet terminates when it enters the state {and_list(terminal_states(spec), 'or')}. The tick of the step "
        "in which a packet terminates is its finish tick. The out port of a packet is the port that the forwarding "
        "step sends it to once it found its route (see Forwarding); a packet has no out port before that.",
        "",
        " ".join([
            "When a PACKET command takes effect, its packet is created in the state `WAITING`, and the simulator "
            "writes `ARRIVE <packet> <port> <address> <size>`, with its in port, its destination address and its "
            "size. When the router lacks its in port, the packet is dropped at once with the reason `NOPORT`. "
            "Otherwise it waits in the ingress queue."] + collect(spec, "packet_rules")),
        "",
        "When a packet that is `WAITING`, `QUEUED` or `SENDING` is dropped, the simulator writes `DROP <packet> "
        "<reason>`, and the packet enters the state `DROPPED`. A queued packet that is dropped leaves its queue, and "
        "a port that was sending the dropped packet stops sending it and becomes `IDLE`. The reasons are:",
        "",
        *[f"- `{r}`: {meaning}." for r, meaning in reasons],
    ])


def core_lookup_text(spec: RouterSpec) -> str:
    if spec.lookup == "LONGEST":
        return ("The lookup rule is `LONGEST`: the packet takes the route with the longest network, the one whose "
                "network has the largest length. Two routes whose networks have the same length and that one address "
                "matches have the same network, so they are one route and there is no tie.")
    if spec.lookup == "FIRST":
        return ("The lookup rule is `FIRST`: the packet takes the route with the smallest number, the oldest of "
                "them.")
    return "The lookup rule is `LAST`: the packet takes the route with the largest number, the newest of them."


def routes(spec: RouterSpec) -> str:
    if spec.lookup in CORE_LOOKUPS:
        lookup = core_lookup_text(spec)
    else:
        d = lookup_owner(spec)
        lookup = d.lookup_text(spec, spec.params(d.NAME))
    may = (" and that no rule of another section keeps it from taking" if restricts(spec, "RESTRICTS_ROUTES")
           else "")
    return "\n\n".join([
        "The router holds a table of routes. A route has a network and a port. Routes are numbered in the order in "
        "which they are created, from 1, and their route order is the order of their numbers. When a ROUTE command "
        "takes effect and the router has the port that it names, then when no route has its network, a new route "
        "is created with that network and that port, with the next number; when a route has its network, that route "
        "now goes to that port and keeps its number. In both cases the simulator writes `ROUTE_SET <network> "
        "<port>`. When the router lacks the port, the command changes nothing, and the simulator writes "
        "`ROUTE_FAILED <network>`. A route stays in the table for the whole run.",
        " ".join([
            f"The routes of a packet are the routes whose network its destination address matches{may}. When a "
            "packet has routes, the lookup rule says which one it takes."] + collect(spec, "route_rules")
            + [lookup]),
    ])


def ingress_text(spec: RouterSpec) -> str:
    if spec.ingress == "FIFO":
        return "The ingress order is `FIFO`: the packets are taken in the order of their numbers, the smallest first."
    if spec.ingress == "PRIORITY":
        return ("The ingress order is `PRIORITY`: the packets are taken by priority, those of priority 1 first, then "
                "those of priority 2, then those of priority 3, and packets of equal priority in the order of their "
                "numbers, the smallest first.")
    return ("The ingress order is `ROUND`: the in ports take turns. The order is made at the start of the step. "
            "Going round the ports in port order, with the first port after the last, from the port that comes "
            "right after the in port of the packet that a forwarding step took last, or from the first port when no "
            "forwarding step has taken a packet yet, each port in its turn puts its next packet in the order: of "
            "its packets that are not in the order yet, the one with the smallest number. A port whose packets are "
            "all in the order is passed over, until every packet has its place.")


def forward_rules(spec: RouterSpec) -> List[str]:
    rules = collect(spec, "forward_rules")
    if len(rules) > 1:
        other = ", or takes care of in another way," if restricts(spec, "TAKES_CARE") else ""
        rules.append("Of the rules that these sentences point to, those that act on a packet that the step takes, "
                     "before its route is looked up, act in the order of the sentences: a packet that one of them "
                     f"drops{other} is not seen by the rules after it.")
    return rules


def forwarding(spec: RouterSpec) -> str:
    kept = (" that no rule of another section keeps out of the step" if restricts(spec, "RESTRICTS_FORWARDING")
            else "")
    head = " ".join([
        "The waiting packets form the ingress queue. In the forwarding step, the simulator takes the waiting "
        f"packets{kept} one by one in the ingress order, up to {packets_text(spec.fwd)} in all in the step, and "
        "forwards each packet that it takes. The other waiting packets wait for the next forwarding step. The "
        "forwarding of a packet counts for the packets after it in the same step: they find the queues and the "
        "routes as it left them.", ingress_text(spec)] + forward_rules(spec))
    out = " ".join([
        "To forward a packet, the simulator finds the route that the packet takes (see Routes). When the packet "
        "has no route, it is dropped with the reason `NOROUTE`. Otherwise the hits of the route grow by 1, and the "
        "port of the route is the out port of the packet."] + collect(spec, "out_rules")
        + ["Then the packet asks to enter the queue of its out port (see Queues)"
           + (", unless a rule that these sentences point to drops it or takes care of it in another way."
              if collect(spec, "out_rules") else ".")])
    return "\n\n".join([head, out])


def core_drop_text(spec: RouterSpec) -> str:
    if spec.drop == "TAIL":
        return "The drop rule is `TAIL`: the packet is dropped with the reason `FULL`."
    if spec.drop == "HEAD":
        return ("The drop rule is `HEAD`: the packets of the queue may be dropped to make room, the first in queue "
                "order first.")
    return ("The drop rule is `LOWEST`: the packets of the queue whose priority is lower than the priority of the "
            "packet, those whose priority has a larger number, may be dropped to make room: those of priority 3 first, then those "
            "of priority 2, and of packets of equal priority the last in queue order first.")


def queue_rules(spec: RouterSpec) -> List[str]:
    rules = sorted(collect(spec, "queue_rules"), key=lambda n: not n.startswith("First,"))
    if len(rules) > 1:
        rules.append("Of the rules that these sentences point to, those that drop a packet that asks to enter a queue "
                     "before its room is checked act in the order of the sentences: a packet that one of them drops "
                     "is not seen by the rules after it.")
    return rules


def queues(spec: RouterSpec) -> str:
    if spec.drop in CORE_DROPS:
        drop = core_drop_text(spec)
    else:
        d = drop_owner(spec)
        drop = d.drop_text(spec, spec.params(d.NAME))
    room = " ".join([
        "Each port has a queue of packets. The queued packets are in queue order, the order in which they entered "
        "their queues, whatever their queues. The bytes of a queue are the sum of the sizes of its packets. A packet "
        "that a port is sending is no longer in its queue. The room of the queue of a port is "
        f"{spec.buffer} bytes minus the bytes of the queue."] + queue_rules(spec))
    fits = collect(spec, "fit_rules")
    if fits:
        enter = (f"A packet fits the queue of a port when its size is at most the room of the queue and "
                 f"{and_list(fits)}. When a packet asks to enter the queue of its out port and it fits the queue, it "
                 "enters the queue: the simulator writes `FORWARD <packet> <port>`, and the packet is `QUEUED`, last "
                 "in queue order. When it does not fit, the drop rule says what happens. " + drop)
        need = ("as few packets as make the packet fit the queue once they have left it, where the room is the room "
                "that the packet found when it asked to enter, with the bytes of these packets added. When the drop "
                "rule lets no packet of the queue be dropped, or when even all the packets that it lets be dropped do "
                "not make it fit")
    else:
        enter = ("When a packet asks to enter the queue of its out port and its size is at most the room of the "
                 "queue, it enters the queue: the simulator writes `FORWARD <packet> <port>`, and the packet is "
                 "`QUEUED`, last in queue order. When its size is larger than the room, the drop rule says what "
                 "happens. " + drop)
        need = ("as few packets as make the room, with the bytes of these packets added, at least the size of the "
                "packet. When the drop rule lets no packet of the queue be dropped, or when even all the packets that it "
                "lets be dropped do not make enough room")
    victims = ("" if spec.drop == "TAIL" and spec.drop in CORE_DROPS else
               "When the drop rule lets packets of the queue be dropped, the simulator first finds how many it must "
               f"drop: in the order of the drop rule, {need}, no packet of the queue is dropped, and the packet is "
               "dropped with the reason `FULL`. Otherwise those packets are dropped one by one, in the order of the "
               "drop rule, each with the reason `PUSHED`, and then the packet enters the queue as said above.")
    return "\n\n".join([s for s in (room, enter, victims) if s])


def core_policy_text(spec: RouterSpec) -> str:
    if spec.policy == "FIFO":
        return ("The scheduling policy is `FIFO`: the packets are considered in queue order, the first queued "
                "first.")
    if spec.policy == "PRIORITY":
        return ("The scheduling policy is `PRIORITY`: the packets are considered by priority, those of priority 1 "
                "first, then those of priority 2, then those of priority 3, and packets of equal priority in queue "
                "order.")
    return ("The scheduling policy is `SHORTEST`: the packets are considered by size, the smallest first, and packets "
            "of equal size in queue order.")


def port_states(spec: RouterSpec) -> List[Tuple[str, str]]:
    states = [("IDLE", "it sends no packet"), ("BUSY", "it sends a packet")]
    for state in collect(spec, "port_states"):
        if state not in states:
            states.append(state)
    return states


def sending(spec: RouterSpec) -> str:
    if spec.policy in CORE_POLICIES:
        policy = core_policy_text(spec)
    else:
        d = policy_owner(spec)
        policy = d.policy_text(spec, spec.params(d.NAME))
    let = ", that the rules of other sections let send" if restricts(spec, "RESTRICTS_PORTS") else ""
    can = " that it may send" if restricts(spec, "RESTRICTS_PORTS") else ""
    begin = " ".join([
        f"In the sending step, for each port in port order that is `IDLE`{let}, when its queue holds a packet{can}, "
        "the port takes the first such packet in the order of the scheduling policy: the simulator writes `SEND "
        "<port> <packet>`, the packet leaves the queue and is `SENDING`, and the port becomes `BUSY` with k "
        f"remaining ticks, where k is {send_ticks_formula(spec)}.", policy] + collect(spec, "send_rules"))
    finish = " ".join([
        "In the transmission step, the remaining ticks of every `BUSY` port go down by 1, one port after another in "
        "port order, and a port whose remaining ticks reach 0 has sent its packet: the simulator writes `SENT <port> "
        "<packet>`, the packet enters the state `SENT`, and the port becomes `IDLE`. A packet that a port begins to "
        "send at tick t with k remaining ticks is sent in the transmission step of tick t + k."]
        + collect(spec, "transmit_rules"))
    states = port_states(spec)
    return "\n".join([
        "At every moment, a port is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        begin,
        "",
        finish,
    ])


def ticks(spec: RouterSpec) -> str:
    end = joined(
        "End check. When t is the `at` of the END command, the simulation ends: the simulator writes the report "
        "(see Report), and the steps below do not happen.", notes_of(spec, "END"))
    transmission = joined("Transmission. The remaining ticks of the busy ports go down, and ports finish sending "
                          "their packets (see Sending).", notes_of(spec, "TRANSMISSION"))
    commands = joined("Commands. The commands with `at=t` take effect, in file order.", notes_of(spec, "COMMANDS"))
    forward = joined("Forwarding. Waiting packets are forwarded (see Forwarding).", notes_of(spec, "FORWARDING"))
    send = joined("Sending. Idle ports begin to send packets (see Sending).", notes_of(spec, "SENDING"))
    tally = joined("Tally. The wait of every `WAITING` or `QUEUED` packet grows by 1, and the busy ticks of every "
                   "`BUSY` port grow by 1.", notes_of(spec, "TALLY"))
    middle = [send, forward] if spec.send_first else [forward, send]
    steps = [end, transmission, commands] + middle + [tally]
    start = notes_of(spec, "START")
    head = ("The simulation runs tick by tick, from tick 0. At the start of tick t, the simulator takes these steps "
            "in order. Every event of a step is written with tick t.")
    if start:
        head += " " + " ".join(start)
    if len(start) > 1:
        head += (" When several of the things that these sentences describe happen at tick t, they happen one after "
                 "another, in the order of the sentences.")
    return "\n".join([head, ""] + [f"{n}. {s}" for n, s in enumerate(steps, 1)])


def field_names(fields: List[str]) -> str:
    return "".join(f" <{f.split(' ', 1)[0].strip('`<>')}>" for f in fields)


def field_text(fields: List[str]) -> str:
    return (" " + " ".join(f"The field {f}." for f in fields)) if fields else ""


def report(spec: RouterSpec) -> str:
    kfields = collect(spec, "packet_report_fields")
    pfields = collect(spec, "port_report_fields")
    rfields = collect(spec, "route_report_fields")
    lines = [
        "`END <t>`, where t is the tick at which the simulation ended.",
        f"A line per packet, in the order of their numbers: `PACKET <packet> <state> <in> <out> <finish> "
        f"<wait>{field_names(kfields)}`. The state is the state of the packet at the end, in is its in port, and "
        "out is its out port, or `-` when it has none. The finish is its finish tick, or `-` when it has not "
        "terminated. The wait is the number of tally steps in which it was `WAITING` or `QUEUED`."
        + field_text(kfields),
        f"A line per port of the router, in port order: `PORT <port> <received> <sent> <bytes> <dropped> "
        f"<busy>{field_names(pfields)}`, where received is the number of packets that arrived on it, those whose `ARRIVE` "
        "event names it, also when they were dropped right after that event, sent the number "
        "of packets that it sent and bytes the sum of their sizes, dropped the number of dropped packets whose out "
        "port it is, and busy its busy ticks." + field_text(pfields),
        f"A line per route, in route order: `ROUTE <network> <port> <hits>{field_names(rfields)}`, where port is the "
        "port that the route goes to at the end and hits its hits: the number of times the forwarding step found "
        "it as the route of a packet." + field_text(rfields),
    ] + collect(spec, "report_lines")
    return "\n".join(["After the last event, the simulator writes the report, with these lines in this order:", ""]
                     + [f"{n}. {line}" for n, line in enumerate(lines, 1)])


CORE_SECTIONS = (
    ("Router", router),
    ("Workload file", workload),
    ("Output", output),
    ("Packets", packets),
    ("Routes", routes),
    ("Forwarding", forwarding),
    ("Queues", queues),
    ("Sending", sending),
    ("Ticks", ticks),
    ("Report", report),
)


def spec_sections(spec: RouterSpec) -> List[Tuple[str, str]]:
    """(title, body) of every section, in order."""
    sections = [(title, fn(spec)) for title, fn in CORE_SECTIONS]
    sections += [(d.TITLE, d.section(spec, p)) for d, p in active(spec)]
    return sections


def render_section(title: str, body: str) -> str:
    return f"## {title}\n\n{body}"


def describe_spec(spec: RouterSpec) -> str:
    return "\n\n".join([intro(spec)] + [render_section(t, b) for t, b in spec_sections(spec)]) + "\n"
