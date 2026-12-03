"""Address translation (see engine/features/nat.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import address_text
from staminabench.benchmarks.router_sim.engine.features.nat import POOL_BASE
from staminabench.benchmarks.router_sim.features.acl import earlier_rules
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, router_creates

SIZES = (2, 3, 4)
IDLES = (3, 4, 5, 6, 8)
def origin_text(spec) -> str:
    """The sentence of a section of this batch on the source address that a packet had when it was created, when
    Address translation is on, else ""."""
    if not spec.has("nat"):
        return ""
    return ("The source address that a packet had when it was created is the one that counts here, also when its "
            "source address was translated later (see Address translation).")


def origin_users(spec):
    """The titles of the sections of batch N2 that are on and use the source address that a packet had when it was
    created."""
    users = []
    if spec.has("conntrack") and spec.param("conntrack", "scope") == "PAIR":
        users.append("Stateful firewall")
    users += [title for name, title in (("quota", "Byte quotas"), ("shun", "Shunning")) if spec.has(name)]
    return users


def pool_address(k: int) -> int:
    return POOL_BASE + k


class NatDef(FeatureDef):
    NAME = "nat"
    TITLE = "Address translation"
    ADDED = ("Ports can now be outside ports, set by OUTSIDE and INSIDE commands, and the router translates the "
             "source addresses of the packets that go to them")

    def sample_params(self, spec, rnd):
        return {"size": rnd.choice(SIZES), "idle": rnd.choice(IDLES), "full": rnd.choice(("DROP", "OLDEST")),
                "inbound": rnd.choice(("ANY", "OUTSIDE"))}

    def param_changes(self, spec, p, rnd):
        size = rnd.choice([v for v in SIZES if v != p["size"]])
        idle = rnd.choice([v for v in IDLES if v != p["idle"]])
        return [
            ParamChange("full", "OLDEST", "When no pool address is free, the mapping used least recently now gives "
                                          "its pool address to the new source") if p["full"] == "DROP" else
            ParamChange("full", "DROP", "When no pool address is free, the packet to translate is now dropped"),
            ParamChange("inbound", "OUTSIDE", "Only the packets whose in port is an outside port now get their "
                                              "destination addresses translated back") if p["inbound"] == "ANY" else
            ParamChange("inbound", "ANY", "The packets now get their destination addresses translated back "
                                          "whatever their in port"),
            ParamChange("size", size, f"The pool of address translation now holds {size} addresses instead of "
                                      f"{p['size']}"),
            ParamChange("idle", idle, f"A mapping of address translation now ends {idle} ticks after its last use "
                                      f"instead of {p['idle']}"),
        ]

    def full_text(self, p) -> str:
        if p["full"] == "DROP":
            return ("When no pool address is free, the packet is dropped with the reason `NOPOOL`: no mapping is "
                    "made, its source address does not change, and the port is its out port.")
        return ("When no pool address is free, the mapping with the earliest last use, and of mappings with the same "
                "last use the one with the smallest pool address, ends first: the simulator writes `UNMAP <address>`, "
                "with its pool address, and the new mapping is then made with that pool address.")

    def created_text(self, spec) -> str:
        kinds = [kind for name, kind in (("mirror", "a copy (see Port mirroring)"),
                                         ("multicast", "a replica (see Groups)"),
                                         ("fragment", "a fragment (see Fragmentation)"),
                                         ("arp", "a parked packet when its resolution ends (see Neighbor "
                                                 "resolution)"))
                 if spec.has(name)]
        text = "Every packet that asks to enter the queue of an outside port is translated in the same way"
        if router_creates(spec):
            text += ", whether a PACKET command or the router created it"
        if kinds:
            text += (", also one that asks to enter a queue at another moment than right after the forwarding step "
                     "found its route, such as " + and_list(kinds))
        text += "."
        if spec.has("spill"):
            text += (" A packet that spills asks to enter the queue of its spill port, so it is translated when the "
                     "spill port is an outside port, whatever the side of the port that it did not enter (see "
                     "Overflow ports).")
        return text

    def translate_text(self, spec, p) -> str:
        where = ("When a packet asks to enter the queue of an outside port and its source address is not a pool "
                 "address, its source address is translated, before the rules of the Queues section act on it, "
                 "whatever the state of the port.")
        if spec.has("fragment"):
            where += (" The rules of Fragmentation act before this one: a packet that is larger than the MTU of the "
                      "port is split first, or dropped with the reason `TOOBIG` and not translated, and then the "
                      "packet and each of its fragments is translated on its own, when it asks to enter the queue.")
        return " ".join([
            where,
            "When its source address is the inside address of a mapping, the packet takes that mapping. Otherwise a "
            "new mapping is made, from the free pool address with the smallest value to the source address of the "
            "packet.",
            self.full_text(p),
            "When the packet takes a mapping, old or new, the last use of the mapping becomes t, the source address "
            "of the packet becomes the pool address of the mapping, and the simulator writes `NAT <packet> "
            "<address>`, with that pool address. Then the packet asks to enter the queue as the Queues section says: "
            "it may enter it or be dropped there, and the mapping stays in both cases.",
            "A packet whose source address is a pool address, in use or free, is never translated, and so a packet is "
            "translated at most once. A packet that asks to enter the queue of an inside port is not translated.",
            self.created_text(spec),
        ])

    def after_text(self, spec) -> str:
        text = ("From then on, the packet has its new source address for every rule that reads the source address "
                "of a packet")
        users = origin_users(spec)
        if users:
            text += (", but for the rules of the " + ("section " if len(users) == 1 else "sections ")
                     + and_list(users) + ", which use the source address that the packet had when it was created")
        text += "."
        before = [title for name, title, on in (
            ("acl", "Access lists", spec.has("acl") and spec.param("acl", "field") == "SRC"),
            ("ecmp", "Equal-cost paths", spec.has("ecmp") and spec.param("ecmp", "pick") == "HASH"),
            ("rpf", "Source checks", spec.has("rpf")), ("pbr", "Policy routes", spec.has("pbr")),
            ("pinning", "Flow pinning", spec.has("pinning")), ("dedup", "Duplicates", spec.has("dedup")),
            ("ratelimit", "Source limits", spec.has("ratelimit")),
            ("mirror", "Port mirroring", spec.has("mirror") and spec.param("mirror", "when") == "ARRIVE"),
            ("toptalkers", "Top talkers", spec.has("toptalkers") and spec.param("toptalkers", "count") == "ARRIVED"
             and spec.param("toptalkers", "key") == "SOURCE")) if on]
        after = [title for name, title, on in (
            ("mirror", "Port mirroring", spec.has("mirror") and spec.param("mirror", "when") != "ARRIVE"),
            ("wfq", "Weighted fair queueing", spec.has("wfq")),
            ("fairsrc", "Fair sources", spec.has("fairsrc")),
            ("coalesce", "Coalescing", spec.has("coalesce") and spec.param("coalesce", "match") == "FLOW"),
            ("toptalkers", "Top talkers", spec.has("toptalkers") and spec.param("toptalkers", "count") == "SENT"
             and spec.param("toptalkers", "key") == "SOURCE")) if on]
        if before:
            text += (" The " + ("rule" if len(before) == 1 else "rules") + " of " + and_list(before) + " read the "
                     "source address of a packet before it asks to enter a queue, so they always read the source "
                     "address that it had when it was created.")
        if after:
            text += (" The " + ("rule" if len(after) == 1 else "rules") + " of " + and_list(after) + " read the "
                     "source address of a packet once it entered a queue or later, so they read its new source "
                     "address when it was translated.")
        if spec.has("flowstats"):
            text += (" The flow statistics take the addresses that the packets have at the end (see Flow "
                     "statistics).")
        return text

    def unnat_text(self, spec, p) -> str:
        if p["inbound"] == "ANY":
            who = ("When the forwarding step takes a packet whose destination address is a pool address in use, "
                   "before its route is looked up, the packet is translated back:")
            keep = "A packet whose destination address is a free pool address, or no pool address, keeps it."
        else:
            who = ("When the forwarding step takes a packet whose in port is an outside port at that moment and whose "
                   "destination address is a pool address in use, before its route is looked up, the packet is "
                   "translated back:")
            keep = ("A packet whose in port is an inside port keeps its destination address, also when it is a pool "
                    "address in use, and so does a packet whose destination address is a free pool address or no "
                    "pool address.")
        text = " ".join([
            who,
            "its destination address becomes the inside address of the mapping of that pool address, the simulator "
            "writes `UNNAT <packet> <address>`, with that inside address, and the last use of the mapping becomes "
            "t. Then the packet goes on with its new destination address, which every rule after this one reads: "
            "its route is looked up for its new destination address.",
            keep,
            "Every packet that the step takes is treated in the same way, whether a PACKET command or the router "
            "created it.",
        ])
        earlier = earlier_rules(spec, self.NAME, "a packet that {them} drops is not translated back, and "
                                                 "the packets that those rules see have the destination address "
                                                 "that they had before.")
        return text + (" " + earlier if earlier else "")

    def expire_text(self, p) -> str:
        idle = p["idle"]
        return (f"In the tally step, after the waits and the busy ticks grew, every mapping whose last use is at tick "
                f"t − {idle - 1} or earlier ends, one after another in the order of their pool addresses, the "
                "smallest first: the simulator writes `UNMAP <address>`, with its pool address, and the pool address "
                f"is free from then on. So a mapping whose last use is at tick u is in use at the ticks u to "
                f"u + {idle - 1}, and it ends in the tally step of tick u + {idle - 1} unless a packet uses it again "
                f"before. For example, a mapping last used at tick 4 ends in the tally step of tick {4 + idle - 1}.")

    def section(self, spec, p):
        size = p["size"]
        return "\n\n".join([
            "Each port is an inside port or an outside port. At tick 0 every port is an inside port. When an "
            "`OUTSIDE` command takes effect and the router has its port and the port is an inside port, the port "
            "becomes an outside port, and the simulator writes `NAT_OUTSIDE <port>`. When an `INSIDE` command takes "
            "effect and the router has its port and the port is an outside port, the port becomes an inside port "
            "again, and the simulator writes `NAT_INSIDE <port>`. Otherwise the command changes nothing, and the "
            "simulator writes `NAT_FAILED <port>`, with the port of the command. These commands act whatever the "
            "state of the port, and they move no packet and change no address.",
            f"The pool holds {size} addresses, the pool addresses: 100.64.0.1 to "
            f"{address_text(pool_address(size))}. A mapping ties a pool address to an inside address, an address "
            "that is not a pool address, and it has a last use, a tick. A pool address is in at most one mapping, and "
            "so is an inside address. At tick 0 there is no mapping. A pool address in use is one that is in a "
            "mapping; the other pool addresses are free.",
            self.translate_text(spec, p) + " " + self.after_text(spec),
            self.unnat_text(spec, p),
            self.expire_text(p),
        ])

    def commands(self, spec, p):
        return ["`OUTSIDE at=<tick> port=<port>`: the port becomes an outside port (see Address translation).",
                "`INSIDE at=<tick> port=<port>`: the port becomes an inside port again (see Address translation)."]

    def events(self, spec, p):
        return [Event("NAT_OUTSIDE", "port", "An OUTSIDE command made the port an outside port."),
                Event("NAT_INSIDE", "port", "An INSIDE command made the port an inside port again."),
                Event("NAT_FAILED", "port", "An OUTSIDE or INSIDE command could not take effect."),
                Event("NAT", "packet, address", "The source address of the packet became the pool address."),
                Event("UNNAT", "packet, address", "The destination address of the packet became the inside "
                                                  "address."),
                Event("UNMAP", "address", "The mapping of the pool address ended.")]

    def packet_rules(self, spec, p):
        return ["The router may change the source address or the destination address of a packet (see Address "
                "translation)."]

    def drop_reasons(self, spec, p):
        if p["full"] == "DROP":
            return [("NOPOOL", "no pool address was free to translate its source address (see Address "
                               "translation)")]
        return []

    def forward_rules(self, spec, p):
        if p["inbound"] == "ANY":
            return ["A packet whose destination address is a pool address in use is translated back before its route "
                    "is looked up (see Address translation)."]
        return ["A packet whose in port is an outside port and whose destination address is a pool address in use is "
                "translated back before its route is looked up (see Address translation)."]

    def queue_rules(self, spec, p):
        what = "translated, or the packet dropped" if p["full"] == "DROP" else "translated"
        return [f"The source address of a packet that asks to enter the queue of an outside port may be {what}, "
                "before the rules of the sentences after this one act on it (see Address translation)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the mappings that were not used for a while end (see Address translation)."]}

    def port_report_fields(self, spec, p):
        return ["`<natted>` is the number of `NAT` events of packets that asked to enter the queue of the port"]

    def report_lines(self, spec, p):
        return ["A line per mapping at the end, in the order of the values of their pool addresses, the smallest "
                "first: `MAPPING <address> <inside> <last>`, with the pool address, the inside address and the last "
                "use of the mapping. There is no such line when there is no mapping at the end."]

    # Workloads

    def shape(self, gen, p, focus):
        """Answers to pool addresses, mostly the first ones (the first sources take them), and a few packets from pool
        addresses."""
        rnd = gen.rnd
        for k in gen.packets:
            if k.tick >= 2 and gen.chance(0.3 if focus else 0.08):
                n = min(rnd.choice((1, 1, 1, 2, 2, 3, 4)), p["size"] + 1)
                k.dst = pool_address(n)
            elif gen.chance(0.04 if focus else 0.01):
                k.src = pool_address(rnd.randint(1, p["size"]))

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        n = rnd.choice((1, 1, 2)) if focus else rnd.choice((0, 1, 1))
        answers = [k.port for k in gen.packets if any(k.dst == pool_address(j) for j in range(1, 5))]
        routed = [r.port for r in gen.routes if r.tick == 0]
        commands = []
        for _ in range(n):
            if routed and gen.chance(0.6):
                port = rnd.choice(routed)
            elif answers and gen.chance(0.7):
                port = rnd.choice(answers)
            else:
                port = gen.port()
            tick = 0 if gen.chance(0.7) else rnd.randint(1, min(10, gen.end - 1))
            commands.append((tick, f"OUTSIDE at={tick} port={port}"))
            if gen.chance(0.2):
                later = rnd.randint(tick, gen.end - 1)
                commands.append((later, f"INSIDE at={later} port={port if gen.chance(0.85) else gen.port()}"))
        if commands and gen.chance(0.1):
            tick = rnd.randint(0, gen.end - 1)
            commands.append((tick, f"OUTSIDE at={tick} port={gen.port()}"))
        return commands
