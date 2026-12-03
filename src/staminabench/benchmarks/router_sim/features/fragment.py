"""Fragmentation (see engine/features/fragment.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange

MTUS = (64, 100, 128, 150, 200, 256, 300)


class FragmentDef(FeatureDef):
    NAME = "fragment"
    TITLE = "Fragmentation"
    ADDED = ("Ports can now have an MTU, set by MTU commands, and a packet larger than the MTU is split into "
             "fragments, unless the key `df` of PACKET commands forbids it")

    def sample_params(self, spec, rnd):
        return {"pieces": rnd.choice(("FULL", "EVEN"))}

    def param_changes(self, spec, p, rnd):
        if p["pieces"] == "FULL":
            return [ParamChange("pieces", "EVEN", "A packet that is split now has pieces as even as can be, instead "
                                                  "of pieces of MTU bytes and the rest")]
        return [ParamChange("pieces", "FULL", "A packet that is split now has pieces of MTU bytes and a last piece "
                                              "with the rest, instead of pieces as even as can be")]

    def pieces_text(self, p) -> str:
        if p["pieces"] == "FULL":
            return ("The first n - 1 pieces have MTU bytes each, and the last piece has the rest: the size minus n - 1 "
                    "times the MTU. For example, a packet of 250 bytes at a port whose MTU is 100 is split into "
                    "pieces of 100, 100 and 50 bytes.")
        return ("The pieces are as even as can be: each one has the size divided by n, rounded down, and the first r "
                "pieces have one byte more, where r is the remainder of that division. For example, a packet of 250 "
                "bytes at a port whose MTU is 100 is split into pieces of 84, 83 and 83 bytes.")

    def section(self, spec, p):
        ttl = " A fragment has no ttl." if spec.has("ttl") else ""
        return "\n\n".join([
            "Each port has an MTU, a number of bytes: the largest size of a packet that may enter its queue in one "
            "piece. An MTU of 0 means no limit, and at tick 0 the MTU of every port is 0. When an `MTU` command takes "
            "effect and the router has its port, whatever the state of the port, the MTU of the port becomes "
            "`mtu`, and the simulator writes `MTU_SET <port> <bytes>`, with the new MTU; `mtu=0` takes the limit "
            "away. The "
            "packets that are queued or being sent keep their sizes. When the router lacks the port, the command "
            "changes nothing, and the simulator writes `MTU_FAILED <port>`.",
            "A packet that a PACKET command with the key `df` creates has df when the value of the key is not 0: it "
            "may not be split. Other packets do not have df, and the packets that the router creates never have it.",
            "When a packet asks to enter the queue of a port whose MTU is not 0 and the size of the packet is larger "
            "than that MTU, the port is the out port of the packet, and these rules act before anything else "
            "happens to the packet at that queue, before the rules of other sections on the queue and before its "
            "room is checked (see Queues). When the packet has df, it is dropped with the reason `TOOBIG`. "
            "Otherwise it is split into n pieces, where n is its size divided by the MTU, rounded up. "
            + self.pieces_text(p),
            "The packet keeps the first piece: its size becomes the size of that piece. For each other piece, in "
            "order, the router creates a fragment: a new packet with the next number, with the in port, the source "
            "address, the destination address and the priority of the packet, and with the size of the piece. Then "
            "the simulator writes `FRAGMENT <packet> <n>`, once. No `ARRIVE` event is written for a fragment, it "
            "does not count as a packet that arrived on a port, and it does not wait in the ingress queue. Then the "
            "packet asks to enter the queue, and after it each fragment, in the order of their numbers, and the port "
            "is the out port of each fragment. No piece is larger than the MTU, so no piece is split again there: "
            "each one enters the queue or is dropped as the Queues section says, whatever happened to the pieces "
            "before it, and the pieces that entered the queue before it are queued packets like any other." + ttl,
        ])

    def commands(self, spec, p):
        return ["`MTU at=<tick> port=<port> mtu=<bytes>`: the MTU of the port becomes `mtu` (see "
                "Fragmentation)."]

    def packet_keys(self, spec, p):
        return [("df=<number>", "The `df` of a PACKET command can be any number.")]

    def events(self, spec, p):
        return [Event("MTU_SET", "port, bytes", "An MTU command set the MTU of the port to the bytes."),
                Event("MTU_FAILED", "port", "An MTU command named a port that the router lacks."),
                Event("FRAGMENT", "packet, number", "The packet was split into that number of pieces, itself and "
                                                    "the fragments that the router created.")]

    def drop_reasons(self, spec, p):
        return [("TOOBIG", "it was larger than the MTU of its out port and had df (see Fragmentation)")]

    def packet_rules(self, spec, p):
        return ["The router also creates packets as fragments of packets that are larger than the MTU of a port "
                "(see Fragmentation)."]

    def queue_rules(self, spec, p):
        return ["First, when a packet asks to enter the queue of a port whose MTU it is larger than, it is split or "
                "dropped, before every other rule of this section acts on it (see Fragmentation)."]

    def port_report_fields(self, spec, p):
        return ["`<mtu>` is the MTU of the port at the end, 0 when it has no limit",
                "`<split>` is the number of packets that were split when they asked to enter its queue"]

    def packet_tokens(self, gen, p, packet, focus):
        if gen.chance(0.25 if focus else 0.08):
            return ["df=0" if gen.chance(0.1) else "df=1"]
        return []

    def extra_commands(self, gen, p, focus):
        commands = []
        n = gen.rnd.randint(1, 3) if focus else gen.rnd.choice((0, 1, 1))
        for _ in range(n):
            tick = 0 if gen.chance(0.6) else gen.rnd.randint(0, 12)
            port = gen.port()
            commands.append((tick, f"MTU at={tick} port={port} mtu={gen.rnd.choice(MTUS)}"))
            if gen.chance(0.2):
                later = min(gen.end - 1, tick + gen.rnd.randint(2, 10))
                commands.append((later, f"MTU at={later} port={port} mtu=0"))
        return commands
