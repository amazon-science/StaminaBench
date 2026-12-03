"""Hand-derived tests of rules where two features meet, on the way of a packet to its out port and in the sending of
a port: neighbor resolution, sleeping ports, backpressure, VLANs, null routes and the route cache, then cut-through,
preemption, copies, the credit of Shaping, Deficit round robin and the low-latency queue, and the counts that these
rules leave. The expected lines follow from the texts of the sections that own each rule."""

from staminabench.benchmarks.router_sim.describe import describe_spec
from router_sim_helpers import run, smoke, spec_of

ARP = {"delay": 2, "life": 10, "limit": 3, "refresh": "USE"}


def events(out):
    return out[:out.index(next(line for line in out if line.startswith("END ")))]


def test_arp_checks_the_final_out_port_after_ecmp_and_tunnel():
    # Neighbor resolution checks the out port after the rules above it on the out port. #1: the sum of the numbers
    # of 1.1.1.1 and 10.0.0.1 is 15, odd, so the pick of HASH gives the second port P2; the tunnel wraps it to 120;
    # then it is parked on P2 (not on P1, the port of the route), and the resolution of 10.0.0.1 on P2 ends at 0 + 2.
    # At 2 it asks to enter the queue of P2 without the out-port rules acting again and is sent with its size 120
    # (2 ticks). #2 at 3 is picked to P2 and wrapped too, and finds 10.0.0.1 resolved on P2 (used at 2, resolved up
    # to 11): it enters the queue of the busy P2 and is sent after #1.
    spec = spec_of(features={"ecmp": {"pick": "HASH"}, "tunnel": {"max": 500, "over": "RAW"}, "arp": ARP})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2 tunnel=20
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=3 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 100", "0 WRAP #1 120", "0 PARK #1 P2",
        "0 RESOLVE P2 10.0.0.1",
        "2 RESOLVED P2 10.0.0.1", "2 FORWARD #1 P2", "2 SEND P2 #1",
        "3 ARRIVE #2 P3 10.0.0.1 100", "3 WRAP #2 120", "3 FORWARD #2 P2",
        "4 SENT P2 #1", "4 SEND P2 #2",
        "6 SENT P2 #2",
        "END 7",
        "PACKET #1 SENT P3 P2 4 0 120", "PACKET #2 SENT P3 P2 6 1 120",
        "PORT P1 0 0 0 0 0 0", "PORT P2 0 2 240 0 4 1", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 P2 2 20 2",
    ]


def test_sleep_route_wake_with_parked_packets():
    # Sleeping ports, ROUTE: both ports are idle with empty queues at the tally steps of 0 and 1 and fall asleep at
    # 1. At 2 the route of #1 is found and its out port P1 is ASLEEP: it wakes before the packet is parked (the
    # parking comes after the rules above it). WAKING until the sending step of 3, then IDLE and empty at the tally
    # steps of 3 and 4: asleep again at 4. At 5 the resolution ends and #1 enters the queue of the ASLEEP P1: only
    # the finding of a route wakes a port, so P1 stays ASLEEP. At 6 the route of #2 is found: P1 wakes, #2 is
    # parked (another address), P1 is IDLE at the sending step of 7 and sends #1. #2 enters at 9 and is sent at once.
    # P1 is idle and empty at the tally steps of 10 and 11: asleep at 11.
    spec = spec_of(ports=2, features={"sleep": {"idle": 2, "wake": 1, "wake_on": "ROUTE"},
                                      "arp": {"delay": 3, "life": 10, "limit": 3, "refresh": "FIXED"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=6 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=12
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "1 SLEEP P1", "1 SLEEP P2",
        "2 ARRIVE #1 P2 10.0.0.1 100", "2 WAKE P1", "2 PARK #1 P1", "2 RESOLVE P1 10.0.0.1",
        "4 SLEEP P1",
        "5 RESOLVED P1 10.0.0.1", "5 FORWARD #1 P1",
        "6 ARRIVE #2 P2 10.0.0.2 100", "6 WAKE P1", "6 PARK #2 P1", "6 RESOLVE P1 10.0.0.2",
        "7 SEND P1 #1",
        "8 SENT P1 #1",
        "9 RESOLVED P1 10.0.0.2", "9 FORWARD #2 P1", "9 SEND P1 #2",
        "10 SENT P1 #2",
        "11 SLEEP P1",
        "END 12",
        # #1 is QUEUED at the tally steps of 5 and 6; parked packets do not wait.
        "PACKET #1 SENT P2 P1 8 2", "PACKET #2 SENT P2 P1 10 0",
        "PORT P1 0 2 200 0 2 3 2", "PORT P2 2 0 0 0 0 1 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_released_packets_do_not_cut_through():
    # The packets that enter a queue when a resolution ends never cut through: #1 enters the queue of the idle P1
    # at 1 and is begun in the sending step with k = 1 tick (sent at 2), not with k + 1. #2 at 3 finds its address
    # resolved and enters the empty queue of the idle P1 in the forwarding step: it cuts through with 1 + 1 ticks.
    # The PORT fields: resolves (Neighbor resolution) before cut (Cut-through).
    spec = spec_of(features={"arp": {"delay": 1, "life": 10, "limit": 3, "refresh": "USE"},
                             "cutthrough": {"extra": 1, "size": 300, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=3 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 100", "0 PARK #1 P1", "0 RESOLVE P1 10.0.0.1",
        "1 RESOLVED P1 10.0.0.1", "1 FORWARD #1 P1", "1 SEND P1 #1",
        "2 SENT P1 #1",
        "3 ARRIVE #2 P3 10.0.0.1 100", "3 FORWARD #2 P1", "3 SEND P1 #2",
        "5 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P1 5 0",
        "PORT P1 0 2 200 0 3 1 1", "PORT P2 0 0 0 0 0 0 0", "PORT P3 2 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_backpressure_looks_at_the_port_of_the_route():
    # Backpressure looks at the queue of the port of the route, before the pick of Equal-cost paths: at 0 #1 (300)
    # enters the queue of P1, so #2, whose route 10.0.0.0/8 goes to P1 with the second port P2, is held although
    # LEAST would pick the empty P2. At 1 the queue of P1 is empty (#1 is being sent): #2 is not held, the queues
    # of P1 and P2 both have 0 bytes, and the tie goes to the port of the route.
    spec = spec_of(features={"backpressure": {"high": 300, "slot": "USED", "order": "KEEP"},
                             "ecmp": {"pick": "LEAST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
        ROUTE at=0 net=20.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P1",
        "0 ARRIVE #1 P3 20.0.0.1 300", "0 ARRIVE #2 P3 10.0.0.1 100",
        "0 FORWARD #1 P1", "0 HELD #2 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1",
        "3 SENT P1 #1", "3 SEND P1 #2",
        "4 SENT P1 #2",
        "END 5",
        "PACKET #1 SENT P3 P1 3 0 0", "PACKET #2 SENT P3 P1 4 3 1",
        "PORT P1 0 2 400 0 4", "PORT P2 0 0 0 0 0", "PORT P3 2 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 P2 0", "ROUTE 20.0.0.0/8 P1 1 - 0",
    ]


def test_group_packets_are_never_held():
    # A packet that goes to the member ports of its group takes no route, so it is never held: #2 enters the queue
    # of P1 although it holds 300 bytes.
    spec = spec_of(features={"backpressure": {"high": 300, "slot": "USED", "order": "KEEP"},
                             "multicast": {"inport": "SKIP", "empty": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        JOIN at=0 group=224.0.0.1 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=224.0.0.1 size=100 prio=2
        END at=5
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 JOINED 224.0.0.1 P1",
        "0 ARRIVE #1 P3 10.0.0.1 300", "0 ARRIVE #2 P3 224.0.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "3 SENT P1 #1", "3 SEND P1 #2",
        "4 SENT P1 #2",
    ]
    assert "PACKET #2 SENT P3 P1 4 3 0" in out


def test_null_source_route_under_strict_and_loose():
    # A null route can be the source route: under STRICT #1, whose source route is the null 1.0.0.0/8, is dropped
    # with the reason SPOOFED; under LOOSE it passes and goes to P1. The hits of the source route do not grow.
    script = """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NULL at=0 net=1.0.0.0/8
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=3
    """
    head = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 1.0.0.0/8 null", "0 ARRIVE #1 P1 10.0.0.1 100"]
    strict = run(spec_of(features={"rpf": {"mode": "STRICT", "default": "USE"}, "blackhole": {"reply": "NONE"}}),
                 script)
    assert events(strict) == head + ["0 DROP #1 SPOOFED"]
    assert "PORT P1 1 0 0 0 0 1" in strict and "ROUTE 1.0.0.0/8 null 0" in strict
    loose = run(spec_of(features={"rpf": {"mode": "LOOSE", "default": "USE"}, "blackhole": {"reply": "NONE"}}),
                script)
    assert events(loose) == head + ["0 FORWARD #1 P1", "0 SEND P1 #1", "1 SENT P1 #1"]


def test_vlan_next_never_leaves_out_a_null_route():
    # VLANs NEXT leaves out the routes whose port is not a member of the VLAN of the packet, but a null route has
    # no port and is never left out: #1 (VLAN 2, which P1 is not a member of) takes the null route 10.0.0.0/16 and
    # is dropped NULLED, not NOROUTE.
    spec = spec_of(features={"vlan": {"start": "ONE", "miss": "NEXT"}, "blackhole": {"reply": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NULL at=0 net=10.0.0.0/16
        JOINVLAN at=0 port=P3 vlan=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2 vlan=2
        END at=2
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.0.0.0/16 null", "0 VLAN_JOIN P3 2",
                           "0 ARRIVE #1 P3 10.0.0.1 100", "0 DROP #1 NULLED"]


def test_vlan_checks_only_the_port_of_the_route():
    # VLANs DROP checks the port of the route, P3, which joined VLAN 2; the pick of HASH (1+1+1+1+10+0+0+1 = 15,
    # odd) then sends #1 to the second port P2, which is a member of VLAN 1 only, and it is not checked there.
    spec = spec_of(features={"vlan": {"start": "ONE", "miss": "DROP"}, "ecmp": {"pick": "HASH"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P3 alt=P2
        JOINVLAN at=0 port=P3 vlan=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2 vlan=2
        END at=3
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P3", "0 VLAN_JOIN P3 2", "0 ARRIVE #1 P3 10.0.0.1 100",
                           "0 FORWARD #1 P2", "0 SEND P2 #1", "1 SENT P2 #1"]


ROUTECACHE_SCRIPT = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    UNROUTE at=1 net=20.0.0.0/8
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    NULL at=2 net=10.0.0.0/8
    PACKET at=2 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=3 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    END at=5
"""


def routecache_spec(flush):
    return spec_of(features={"unroute": {"queued": "KEEP"}, "blackhole": {"reply": "NONE"},
                             "routecache": {"size": 2, "flush": flush, "cost": "FREE"}})


def test_routecache_flush_with_unroute_and_null():
    # FLUSH: #1 and #2 miss and make entries. The UNROUTE at 1 leaves the cache as it is, so #3 hits the entry of
    # 10.0.0.1; #4 misses, as its entry holds the withdrawn route, the entry leaves the cache, and #4 has no route.
    # The NULL command at 2 writes ROUTE_SET and empties the cache: #5 misses, its lookup finds the null route,
    # which makes an entry, and #5 is dropped NULLED; #6 hits that entry and is dropped NULLED too.
    out = run(routecache_spec("FLUSH"), ROUTECACHE_SCRIPT)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 20.0.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P1 #1", "1 SENT P2 #2", "1 ROUTE_GONE 20.0.0.0/8",
        "1 ARRIVE #3 P3 10.0.0.1 100", "1 ARRIVE #4 P3 20.0.0.1 100",
        "1 FORWARD #3 P1", "1 DROP #4 NOROUTE", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 ROUTE_SET 10.0.0.0/8 null", "2 ARRIVE #5 P3 10.0.0.1 100", "2 DROP #5 NULLED",
        "3 ARRIVE #6 P3 10.0.0.1 100", "3 DROP #6 NULLED",
    ]
    assert out[-5:] == ["ROUTE 10.0.0.0/8 null 4 ACTIVE", "ROUTE 20.0.0.0/8 P2 1 GONE", "BLACKHOLE 2 0",
                        "CACHE 2 4", "CACHED 10.0.0.1 10.0.0.0/8"]


def test_routecache_keep_with_null():
    # KEEP: the NULL command leaves the cache as it is, so #5 hits the entry of 10.0.0.1, whose route is now null:
    # it is dropped NULLED, and so is #6. Hits: #3, #5, #6; misses: #1, #2, #4.
    out = run(routecache_spec("KEEP"), ROUTECACHE_SCRIPT)
    assert "2 DROP #5 NULLED" in out and "3 DROP #6 NULLED" in out
    assert out[-2:] == ["CACHE 3 3", "CACHED 10.0.0.1 10.0.0.0/8"]


def test_null_command_clears_the_tunnel():
    # A NULL command leaves its route with no tunnel: the ROUTE line shows `-` for the tunnel at the end.
    spec = spec_of(features={"blackhole": {"reply": "NONE"}, "tunnel": {"max": 500, "over": "RAW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 tunnel=20
        NULL at=1 net=10.0.0.0/8
        END at=2
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "1 ROUTE_SET 10.0.0.0/8 null"]
    assert "ROUTE 10.0.0.0/8 null 0 - 0" in out


def test_held_packets_wait_and_are_marked_again():
    # #1 is being sent from 0 to 3, and #2 (300) is queued at P1 from 1 to 3. At 2 #3 is marked (priority 1, REMARK)
    # and held, as the queue of P1 holds 300 bytes. At 3 #3 is a waiting packet of P3: #4 arrives with 1 waiting
    # packet of P3, #5 with 2, the limit, and is dropped INGRESS. In the forwarding step of 3, #3 is marked again
    # (its priority does not change: no event, but the matched count grows) and held again, as #2 is still queued
    # (the sending step comes after). At 4 the queue is empty: #3 enters it.
    spec = spec_of(features={"backpressure": {"high": 300, "slot": "USED", "order": "KEEP"},
                             "ingresscap": {"limit": 2, "drop": "TAIL"},
                             "remark": {"when": "FORWARD", "match": "FIRST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        MARK at=0 net=10.0.0.3/32 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
        PACKET at=2 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=3 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=3 in=P3 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
        END at=8
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 MARK_SET 10.0.0.3/32 1",
        "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 ARRIVE #2 P2 10.0.0.2 300", "1 FORWARD #2 P1",
        "2 ARRIVE #3 P3 10.0.0.3 100", "2 REMARK #3 1", "2 HELD #3 P1",
        "3 SENT P1 #1", "3 ARRIVE #4 P3 20.0.0.1 100", "3 ARRIVE #5 P3 20.0.0.2 100", "3 DROP #5 INGRESS",
        "3 HELD #3 P1", "3 FORWARD #4 P2", "3 SEND P1 #2", "3 SEND P2 #4",
        "4 SENT P2 #4", "4 FORWARD #3 P1",
        "6 SENT P1 #2", "6 SEND P1 #3",
        "7 SENT P1 #3",
        "END 8",
        "PACKET #1 SENT P2 P1 3 0 0 2", "PACKET #2 SENT P2 P1 6 2 0 2", "PACKET #3 SENT P3 P1 7 4 2 1",
        "PACKET #4 SENT P3 P2 4 0 0 2", "PACKET #5 DROPPED P3 - 3 0 0 2",
        "PORT P1 0 3 700 0 7 0", "PORT P2 2 1 100 0 1 0", "PORT P3 3 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P1 5", "ROUTE 20.0.0.0/8 P2 1",
        "MARK 10.0.0.3/32 1 3",
    ]


def test_mirror_send_copies_each_begin_after_preemption():
    # SEND: #1 is copied when P1 begins it at 0 (copy #2 at priority 3, sent by P2 in the same step). At 1 #3
    # (priority 1) stops P1; FIFO takes #1 again, and its new begin makes a new copy, #4. #3 is copied when P1
    # begins it at 4.
    spec = spec_of(features={"preempt": {"lower": "LOWER", "resume": "RESTART"},
                             "mirror": {"when": "SEND", "prio": "LOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MIRROR at=0 from=P1 to=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        END at=8
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MIRROR_SET P1 P2", "0 ARRIVE #1 P3 10.0.0.1 300",
        "0 FORWARD #1 P1", "0 SEND P1 #1", "0 COPY #2 #1", "0 FORWARD #2 P2", "0 SEND P2 #2",
        "1 ARRIVE #3 P3 10.0.0.2 100", "1 FORWARD #3 P1", "1 PREEMPT P1 #1",
        "1 SEND P1 #1", "1 COPY #4 #1", "1 FORWARD #4 P2",
        "3 SENT P2 #2", "3 SEND P2 #4",
        "4 SENT P1 #1", "4 SEND P1 #3", "4 COPY #5 #3", "4 FORWARD #5 P2",
        "5 SENT P1 #3",
        "6 SENT P2 #4", "6 SEND P2 #5",
        "7 SENT P2 #5",
    ]


def test_mirror_sent_does_not_copy_a_lost_packet():
    # SENT: the link of P1 is noisy in the transmission step of 1, so #1 is lost there (no SENT event, no copy) and
    # queued again; it is sent at 2 and copied then.
    spec = spec_of(features={"noise": {"retry": "RESEND", "tries": 1, "place": "SAME"},
                             "mirror": {"when": "SENT", "prio": "LOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NOISE at=0 port=P1 ticks=1
        MIRROR at=0 from=P1 to=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 NOISY P1 1", "0 MIRROR_SET P1 P2", "0 ARRIVE #1 P3 10.0.0.1 100",
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 LOST P1 #1", "1 SEND P1 #1",
        "2 SENT P1 #1", "2 COPY #2 #1", "2 FORWARD #2 P2", "2 SEND P2 #2",
        "3 SENT P2 #2",
    ]


def test_preempt_resume_after_cut_through_and_no_gap():
    # #1 (300) cuts through at P1 with 3 + 1 ticks. #2 (priority 1) enters the queue in the same forwarding step and
    # stops P1: #1 keeps its 4 remaining ticks, the extra tick counted. A stop is no send, so no gap follows: P1 is
    # IDLE and PRIORITY sends #2 in the sending step of 0. #2 is sent at 1 and P1 is GAP until 1 + 2. At 3 P1 begins
    # #1 again with 4 remaining ticks: sent at 7. A stopped packet never cuts through.
    spec = spec_of(policy="PRIORITY", features={"preempt": {"lower": "LOWER", "resume": "RESUME"},
                                                "gap": {"gap": 2, "small": "ALL"},
                                                "cutthrough": {"extra": 1, "size": 300, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        END at=9
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 300", "0 ARRIVE #2 P3 10.0.0.2 100",
        "0 FORWARD #1 P1", "0 SEND P1 #1", "0 FORWARD #2 P1", "0 PREEMPT P1 #1", "0 SEND P1 #2",
        "1 SENT P1 #2",
        "3 SEND P1 #1",
        "7 SENT P1 #1",
    ]


def drain_sleep_spec(wake_on):
    return spec_of(ports=2, features={"sleep": {"idle": 2, "wake": 1, "wake_on": wake_on},
                                      "drain": {"routes": "DROP"}})


DRAIN_SLEEP_SCRIPT = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    DRAIN at=2 port=P1
    PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    RESUME at=5 port=P1
    PACKET at=6 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    END at=10
"""


def test_drain_of_an_asleep_port_queue_wake():
    # Both ports fall asleep at 1. The DRAIN at 2 keeps P1 ASLEEP, which is not IDLE: no OFF. QUEUE: #1 is dropped
    # DRAINED and enters no queue, so P1 does not wake. RESUME keeps the state ASLEEP. #2 enters the queue at 6 and
    # wakes P1, which sends it at 7; P1 is idle and empty at the tally steps of 8 and 9 and falls asleep at 9.
    out = run(drain_sleep_spec("QUEUE"), DRAIN_SLEEP_SCRIPT)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 SLEEP P1", "1 SLEEP P2", "2 DRAIN P1",
        "3 ARRIVE #1 P2 10.0.0.1 100", "3 DROP #1 DRAINED",
        "5 RESUMED P1",
        "6 ARRIVE #2 P2 10.0.0.2 100", "6 FORWARD #2 P1", "6 WAKE P1",
        "7 SEND P1 #2", "8 SENT P1 #2", "9 SLEEP P1",
        "END 10",
        "PACKET #1 DROPPED P2 P1 3 0", "PACKET #2 SENT P2 P1 8 1",
        "PORT P1 0 1 100 1 1 2 0", "PORT P2 2 0 0 0 0 1 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_drain_of_an_asleep_port_route_wake():
    # ROUTE: the route of #1 is found and P1 wakes before #1 is dropped DRAINED. P1 is IDLE at the sending step of
    # 4 and turns OFF at its end. RESUME makes it IDLE; it is idle and empty at the tally step of 5, busy at 6,
    # idle and empty at 7 and 8: asleep at 8.
    out = run(drain_sleep_spec("ROUTE"), DRAIN_SLEEP_SCRIPT)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 SLEEP P1", "1 SLEEP P2", "2 DRAIN P1",
        "3 ARRIVE #1 P2 10.0.0.1 100", "3 WAKE P1", "3 DROP #1 DRAINED",
        "4 OFF P1",
        "5 RESUMED P1",
        "6 ARRIVE #2 P2 10.0.0.2 100", "6 FORWARD #2 P1", "6 SEND P1 #2", "7 SENT P1 #2", "8 SLEEP P1",
    ]


def test_cut_through_needs_the_credit_under_hold():
    # #1 (300) cuts through with the whole credit 300, which goes to 0. The sending steps of 0, 1 and 2 give 150.
    # #2 (250) enters the empty queue of the idle P1 at 3, but the credit 150 is smaller than its size: no
    # cut-through. The sending step of 3 gives 200: P1 is held. At 4 the credit is 250: P1 begins #2 (3 ticks), and
    # the sending steps of 5, 6 and 7 give the credit 150 at the end.
    spec = spec_of(features={"shaper": {"burst": 300, "fill": 50, "skip": "HOLD"},
                             "cutthrough": {"extra": 0, "size": 300, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=3 in=P3 src=1.1.1.1 dst=10.0.0.2 size=250 prio=2
        END at=8
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "3 SENT P1 #1", "3 ARRIVE #2 P3 10.0.0.2 250", "3 FORWARD #2 P1",
        "4 SEND P1 #2",
        "7 SENT P1 #2",
    ]
    assert "PORT P1 0 2 550 0 6 150 1 1" in out


def test_drr_looks_for_a_packet_when_held():
    # DRR: current priority 3, deficits 0. #1 (priority 2, 200) is the only packet: priority 2 becomes current and
    # its deficit grows to 100, then to 200, and #1 fits. The credit 100 is smaller than 200: the port is held, but
    # the current priority and the deficit changed all the same. In the later steps #1 fits its deficit, which does
    # not grow. The credit never reaches 200: held in the sending steps of 0, 1 and 2.
    spec = spec_of(policy="DRR", features={"shaper": {"burst": 100, "fill": 50, "skip": "HOLD"},
                                           "drr": {"quantum": 100, "weights": "EQUAL", "empty": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        END at=3
    """)
    assert "PORT P1 0 0 0 0 0 100 3 2 0 200 0" in out


def test_drr_with_llq_takes_another_priority():
    # DRR, quantum 300: at 0 #1 (priority 3) makes priority 3 grow to 300 and is sent (deficit 200). At 1 the
    # current priority 3 has #2, which fits 200, so the DRR order is #2, #3; the run of P1 is 0, below 2, so the
    # low-latency queue takes #3 (priority 1): the current priority stays 3 and the deficit of priority 1 goes
    # down to -100. At 2 #2 fits the deficit 200 of priority 3: 100 left.
    spec = spec_of(policy="DRR", features={"llq": {"burst": 2, "other": "POLICY"},
                                           "drr": {"quantum": 300, "weights": "EQUAL", "empty": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ARRIVE #2 P3 10.0.0.2 100", "1 ARRIVE #3 P3 10.0.0.3 100",
        "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 SEND P1 #2",
        "3 SENT P1 #2",
    ]
    assert "PORT P1 0 3 300 0 3 0 3 -100 0 100" in out


def test_drr_with_cut_through():
    # A port does not look for a packet that cuts through: the current priority stays 3 and no deficit grows, but
    # the deficit of priority 2 goes down by 200.
    spec = spec_of(policy="DRR", features={"drr": {"quantum": 100, "weights": "EQUAL", "empty": "KEEP"},
                                           "cutthrough": {"extra": 0, "size": 300, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        END at=3
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 200", "0 FORWARD #1 P1",
                           "0 SEND P1 #1", "2 SENT P1 #1"]
    assert "PORT P1 0 1 200 0 2 3 0 -200 0 1" in out


def test_watermark_counts_the_stopped_packet():
    # ENTER: #1 enters (300: new peak). #2 (priority 1) enters at 1 and stops P1; the stopped #1 is back in the
    # queue at the measure: 400, a new peak at 1. P1 is busy at the tally steps of 0 to 4.
    spec = spec_of(features={"preempt": {"lower": "LOWER", "resume": "RESTART"},
                             "watermark": {"at": "ENTER", "ties": "FIRST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        END at=6
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 300", "0 FORWARD #1 P1", "0 PEAK P1 300",
        "0 SEND P1 #1",
        "1 ARRIVE #2 P3 10.0.0.2 100", "1 FORWARD #2 P1", "1 PREEMPT P1 #1", "1 PEAK P1 400", "1 SEND P1 #1",
        "4 SENT P1 #1", "4 SEND P1 #2",
        "5 SENT P1 #2",
    ]
    assert "PORT P1 0 2 400 0 5 1 400 1" in out


def test_histogram_include_counts_a_paused_busy_port():
    # INCLUDE: a paused port that is BUSY is sending its packet, which counts in its load: P1 sends #1 from 0 to 3
    # while it is paused from 1: loads 1, 1, 1 at the tally steps of 0, 1 and 2, then 0 at 3.
    spec = spec_of(features={"pause": {"prios": "ALL", "again": "EXTEND"},
                             "histogram": {"unit": "PACKETS", "width": 100, "sending": "INCLUDE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PAUSE at=1 port=P1 ticks=2
        END at=4
    """)
    assert "QHIST P1 1 3 0 0" in out


def test_arrival_rules_in_one_order():
    # linkdown first: #1 arrives on the DOWN port P2 and is dropped DOWN; it is not checked by the source limit and
    # not copied. #2: the ingress limit passes, the source limit counts it, the marking rule gives it priority 1,
    # then the VLAN check passes, and the copy #3 (SAME: priority 1) is made last. #4 is marked, then dropped VLAN
    # (VLAN 2, which P1 is not a member of), and not copied. #5: the third packet of 1.1.1.1 in the window, after
    # #2 and #4, which passed the source limit (count 2), so it is dropped LIMITED before it is marked.
    spec = spec_of(features={"ingresscap": {"limit": 4, "drop": "TAIL"},
                             "ratelimit": {"window": 4, "count": 2, "scope": "SOURCE", "windows": "FIXED"},
                             "remark": {"when": "ARRIVAL", "match": "FIRST"},
                             "vlan": {"start": "ONE", "miss": "DROP"},
                             "linkdown": {"queue": "KEEP", "routes": "KEEP"},
                             "mirror": {"when": "ARRIVE", "prio": "SAME"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P3
        MARK at=0 net=10.0.0.0/8 prio=1
        MIRROR at=0 from=P1 to=P2
        DOWN at=0 port=P2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2 vlan=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        END at=3
    """)
    assert events(out)[:15] == [
        "0 ROUTE_SET 10.0.0.0/8 P3", "0 MARK_SET 10.0.0.0/8 1", "0 MIRROR_SET P1 P2", "0 LINK_DOWN P2",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 DROP #1 DOWN",
        "0 ARRIVE #2 P1 10.0.0.2 100", "0 REMARK #2 1", "0 COPY #3 #2", "0 FORWARD #3 P2",
        "0 ARRIVE #4 P1 10.0.0.3 100", "0 REMARK #4 1", "0 DROP #4 VLAN",
        "0 ARRIVE #5 P1 10.0.0.4 100", "0 DROP #5 LIMITED",
    ]


def test_backpressure_free_slot_only_for_the_step_that_holds():
    # FREE: #2 is held at 0 and gives its place back, so #3 is taken too. At 1 #2 is not held again: it counts as
    # usual, so the step takes #2 and #4, and #5 waits for the step of 2.
    spec = spec_of(features={"backpressure": {"high": 300, "slot": "FREE", "order": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.9 size=300 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.9 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.9 size=100 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.9 size=100 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.9 size=100 prio=2
        END at=7
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ARRIVE #1 P1 10.0.0.9 300",
        "0 ARRIVE #2 P2 10.0.0.9 300", "0 ARRIVE #3 P3 20.0.0.9 100",
        "0 FORWARD #1 P1", "0 HELD #2 P1", "0 FORWARD #3 P2", "0 SEND P1 #1", "0 SEND P2 #3",
        "1 SENT P2 #3", "1 ARRIVE #4 P3 20.0.0.9 100", "1 ARRIVE #5 P3 20.0.0.9 100",
        "1 FORWARD #2 P1", "1 FORWARD #4 P2", "1 SEND P2 #4",
        "2 SENT P2 #4", "2 FORWARD #5 P2", "2 SEND P2 #5",
        "3 SENT P1 #1", "3 SENT P2 #5", "3 SEND P1 #2",
        "6 SENT P1 #2",
    ]


def test_demoted_packet_in_the_ingress_order():
    # Ingress PRIORITY. At 0 #1 takes the 300 tokens of P1; #2 exceeds the bucket and is demoted to priority 3, then
    # held (the queue of P1 holds 300 bytes). At 1 the ingress order uses the new priority: #3 (priority 2) comes
    # before #2, which exceeds the 50 tokens of P1 again and, of priority 3 now, is dropped POLICED.
    spec = spec_of(ingress="PRIORITY", features={"police": {"burst": 300, "fill": 50, "exceed": "DEMOTE"},
                                                 "backpressure": {"high": 300, "slot": "USED", "order": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=300 prio=1
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.2 size=200 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        END at=5
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P1 10.0.0.1 300", "0 ARRIVE #2 P1 10.0.0.2 200",
        "0 FORWARD #1 P1", "0 DEMOTED #2", "0 HELD #2 P1", "0 SEND P1 #1",
        "1 ARRIVE #3 P2 10.0.0.3 100", "1 FORWARD #3 P1", "1 DROP #2 POLICED",
        "3 SENT P1 #1", "3 SEND P1 #3",
        "4 SENT P1 #3",
    ]


def test_group_packets_count_whatever_the_queues_do():
    # The GROUP field packets counts #1, which had out ports, although it and its replica were both dropped FULL
    # (700 bytes, buffer 600); the replica #2 counts only in replicas.
    spec = spec_of(features={"multicast": {"inport": "SKIP", "empty": "DROP"}})
    out = run(spec, """
        JOIN at=0 group=224.0.0.1 port=P1
        JOIN at=0 group=224.0.0.1 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=224.0.0.1 size=700 prio=2
        END at=2
    """)
    assert events(out) == ["0 JOINED 224.0.0.1 P1", "0 JOINED 224.0.0.1 P2", "0 ARRIVE #1 P3 224.0.0.1 700",
                           "0 REPLICA #2 #1", "0 DROP #1 FULL", "0 DROP #2 FULL"]
    assert out[-1] == "GROUP 224.0.0.1 P1,P2 1 1"


def test_down_and_up_end_a_gap():
    # #1 is sent at 1 and P1 enters GAP until 3, but the DOWN and UP commands of 1 make it IDLE: it sends #2 in the
    # sending step of 1 (the queue keeps #2 under KEEP).
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "KEEP"}, "gap": {"gap": 2, "small": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=2.2.2.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=2.2.2.2 size=100 prio=2
        DOWN at=1 port=P1
        UP at=1 port=P1
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 2.2.2.2 100", "0 ARRIVE #2 P2 2.2.2.2 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 LINK_DOWN P1", "1 LINK_UP P1", "1 SEND P1 #2",
        "2 SENT P1 #2",
    ]


def test_drained_by_the_second_port_under_avoid():
    # AVOID leaves out routes to draining ports, but the second port of a route is not a route: #1 (sum 15, odd)
    # goes to the draining P2 and is dropped DRAINED, with P2 as its out port. P2 turns OFF at the end of the
    # sending step.
    spec = spec_of(features={"ecmp": {"pick": "HASH"}, "drain": {"routes": "AVOID"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
        DRAIN at=0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=2
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 DRAIN P2", "0 ARRIVE #1 P3 10.0.0.1 100",
                           "0 DROP #1 DRAINED", "0 OFF P2"]
    assert "PACKET #1 DROPPED P3 P2 0 0" in out


def test_alts_count_over_the_whole_run():
    # The pick chose the second port P2 for #1 (sum 23, odd); the NULL command leaves the route with no second port
    # but keeps its alts, as it keeps its hits. The Output table gives the NULL meaning of ROUTE_SET.
    spec = spec_of(features={"ecmp": {"pick": "HASH"}, "blackhole": {"reply": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
        PACKET at=1 in=P3 src=10.0.0.1 dst=10.0.0.2 size=100 prio=1
        NULL at=3 net=10.0.0.0/8
        END at=5
    """)
    assert "ROUTE 10.0.0.0/8 null 1 - 1" in out
    assert ("| `ROUTE_SET` | network, port | A ROUTE command made the route to the network go to the port. A NULL "
            "command writes it too, with `null` as the port, when it makes the route to the network null (see Null "
            "routes). |") in describe_spec(spec)


def test_smoke_ports_and_sending():
    smoke(["arp", "ecmp", "spill", "tunnel", "sleep", "backpressure", "cutthrough", "shaper", "drr", "llq",
           "preempt", "mirror", "noise", "routecache", "unroute", "blackhole", "drain", "gap", "watermark", "vlan",
           "rpf", "multicast", "pause", "histogram", "remark", "ingresscap"],
          n_specs=6, n_workloads=8)
