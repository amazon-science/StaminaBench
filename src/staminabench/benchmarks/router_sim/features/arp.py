"""Neighbor resolution (see engine/features/arp.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, packets_text, ticks_text

DELAYS = (1, 2, 3)
LIVES = (6, 8, 10, 12)
LIMITS = (2, 3, 4)


class ArpDef(FeatureDef):
    NAME = "arp"
    TITLE = "Neighbor resolution"
    ADDED = "A port now resolves the destination address of a packet before it queues packets for that address"

    def sample_params(self, spec, rnd):
        return {"delay": rnd.choice(DELAYS), "life": rnd.choice(LIVES), "limit": rnd.choice(LIMITS),
                "refresh": rnd.choice(("USE", "FIXED"))}

    def param_changes(self, spec, p, rnd):
        delay = rnd.choice([v for v in DELAYS if v != p["delay"]])
        life = rnd.choice([v for v in LIVES if v != p["life"]])
        limit = rnd.choice([v for v in LIMITS if v != p["limit"]])
        return [
            ParamChange("refresh", "FIXED", "A resolved address now stays resolved for a fixed time after its "
                                            "resolution ended, whatever its use") if p["refresh"] == "USE" else
            ParamChange("refresh", "USE", "A resolved address now stays resolved for a time after its last use"),
            ParamChange("delay", delay, f"A resolution now takes {ticks_text(delay)} instead of {p['delay']}"),
            ParamChange("life", life, f"The life of a resolved address is now {life} ticks instead of {p['life']}"),
            ParamChange("limit", limit, f"Up to {packets_text(limit)} per address and port may now be parked, "
                                        f"instead of {p['limit']}"),
        ]

    def section(self, spec, p):
        delay, life, limit = p["delay"], p["life"], p["limit"]
        final = [text for name, text in (("ecmp", "the second port of its route (see Equal-cost paths)"),
                                         ("spill", "the spill port of its route (see Overflow ports)"))
                 if spec.has(name)]
        after = (" So the port on which it is checked is its out port after those rules, such as "
                 f"{and_list(final, 'or')}." if final else "")
        if spec.has("tunnel"):
            after += (" A packet that the tunnel of its route wrapped is checked, and parked, with its new size (see "
                      "Tunnels).")
        untaken = [text for name, text in (("mirror", "a copy (see Port mirroring)"),
                                           ("multicast", "a packet that goes to the member ports of its group or "
                                                         "one of its replicas (see Groups)"),
                                           ("fragment", "the fragments of a packet (see Fragmentation)"))
                   if spec.has(name)]
        if untaken:
            givers = [words for feature, words in (("pbr", "a policy route (see Policy routes)"),
                                         ("pinning", "a pin (see Flow pinning)")) if spec.has(feature)]
            found = f"by its route or by {and_list(givers, 'or')}" if givers else "by its route"
            after += (f" Only a packet whose out port the forwarding step found, {found}, is checked. A packet that "
                      f"asks to enter a queue in another way, such as {and_list(untaken, 'or')}, is never checked or "
                      "parked, and it does not use the address.")
        used = " The address is used on the port at that tick (see below)." if p["refresh"] == "USE" else ""
        check = (
            "Each port resolves the addresses of the packets that it is to send. At every moment, an address is "
            "resolved on a port or not, and at tick 0 no address is resolved on any port. Once the forwarding step "
            "has found the out port of a packet, after the rules of the sections above this one on the out port (see "
            "Forwarding), right before the packet asks to enter the queue of its out port, the simulator checks the "
            "destination address of the packet on its out port. A packet that those rules held or dropped is not "
            f"checked.{after} When the address is resolved on the port, the "
            f"packet asks to enter the queue of the port as usual.{used} Otherwise, when fewer than "
            f"{packets_text(limit)} are parked for that address on that port, the packet is parked: it enters the "
            "state `PARKED` and keeps its out port, and the simulator writes `PARK <packet> <port>`. Then, when no "
            "resolution of that address on that port is running, one starts: the simulator writes `RESOLVE <port> "
            f"<address>`, with the port and the address. A resolution that starts at tick t ends at tick t + {delay}. "
            f"When {packets_text(limit)} are already parked for that address on that port, the packet is dropped "
            "with the reason `UNRESOLVED`.")
        end = (
            "A resolution ends at the start of the forwarding step of the tick at which it ends, before the step "
            "takes any packet. When several resolutions end at the same tick, they end one after another, in the "
            "order in which they started. When a resolution ends, the simulator writes `RESOLVED <port> <address>`, "
            "the address is resolved on the port from then on, and the packets parked for that address on that port "
            "ask to enter the queue of the port, one by one in the order of their numbers (see Queues): each of them "
            "enters the queue or is dropped. Their routes are not looked up again, whatever happened to the routes "
            "and the ports since they were parked, and they do not count among the packets that the forwarding step "
            "takes. The rules of the Forwarding section on the out port do not act on them again: each one asks to "
            "enter the queue of the port on which it was parked.")
        if spec.has("linkdown"):
            end += (
                " When the port is `DOWN` at the moment the resolution ends, the resolution fails instead: the "
                "simulator writes `RESOLVE_FAILED <port> <address>`, the address stays unresolved on the port, and "
                "the packets parked for that address on that port are dropped with the reason `UNRESOLVED`, one by "
                "one in the order of their numbers. Otherwise the state of a port does not matter to resolutions: a "
                "resolution can start on a port that is `DOWN`, and a port whose link goes down or comes back keeps "
                "its parked packets, its running resolutions and its resolved addresses.")
        end += (" A parked packet that is dropped is dropped like a waiting packet: the simulator writes `DROP "
                "<packet> <reason>`, and the packet enters the state `DROPPED`.")
        if p["refresh"] == "USE":
            lasts = (
                "An address is used on a port at the tick at which a resolution of it on that port ends, and at "
                "every tick at which a packet finds it resolved on that port as said above. An address that was "
                f"last used on a port at tick u is resolved on it at the ticks u to u + {life - 1}, and it is not "
                f"resolved from tick u + {life} on, until another resolution of it on that port ends.")
        else:
            lasts = (
                "An address whose resolution on a port ended at tick u is resolved on it at the ticks u to u + "
                f"{life - 1}, whatever packets find it resolved, and it is not resolved from tick u + {life} on, "
                "until another resolution of it on that port ends.")
        wait = ("its wait does not grow, and it is never dropped for its wait (see Queue aging)" if spec.has("aging")
                else "and its wait does not grow")
        lasts += (" While an address is resolved on a port, no resolution of it on that port starts. A parked packet "
                  "is not `WAITING` and not `QUEUED`: it is not in the ingress queue and in no queue, the forwarding "
                  f"step does not take it, {wait}.")
        return "\n\n".join([check, end, lasts])

    def events(self, spec, p):
        events = [Event("PARK", "packet, port", "The packet was parked until the port resolves its destination "
                                                "address."),
                  Event("RESOLVE", "port, address", "A resolution of the address on the port started."),
                  Event("RESOLVED", "port, address", "The resolution of the address on the port ended: the address "
                                                     "is resolved on the port.")]
        if spec.has("linkdown"):
            events.append(Event("RESOLVE_FAILED", "port, address", "The resolution of the address on the port "
                                                                   "failed, because the port was `DOWN`."))
        return events

    def states(self, spec, p):
        return [("PARKED", "it waits for its out port to resolve its destination address (see Neighbor "
                           "resolution)")]

    def drop_reasons(self, spec, p):
        return [("UNRESOLVED", "its out port had not resolved its destination address (see Neighbor resolution)")]

    def out_rules(self, spec, p):
        return ["When the destination address of the packet is not resolved on its out port, the packet does not ask "
                "to enter the queue now: it is parked, or dropped (see Neighbor resolution)."]

    def step_notes(self, spec, p):
        return {"FORWARDING": ["First, before the step takes any packet, the resolutions that end at tick t end "
                               "(see Neighbor resolution)."]}

    def port_report_fields(self, spec, p):
        return ["`<resolves>` is the number of resolutions that started on the port"]

    def shape(self, gen, p, focus):
        """Destinations that repeat, so that resolved addresses are used and parked packets pile up."""
        if not focus or not gen.hosts:
            return
        hot = gen.rnd.sample(gen.hosts, min(2, len(gen.hosts)))
        for packet in gen.packets:
            if gen.chance(0.4):
                packet.dst = gen.rnd.choice(hot)
