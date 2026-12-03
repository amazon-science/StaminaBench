"""Hand-derived tests of rules where two features meet, most of them around the trains of Coalescing and the ports
of Link bundles: the packets that a train takes, the queues that a partner port takes from, and the counts, logs and
policy routes of sleeping, draining and down ports. The expected lines follow from the texts of the sections that own
each rule."""

from staminabench.benchmarks.router_sim.describe import describe_spec
from router_sim_helpers import run, smoke, spec_of


def events(out):
    return out[:out.index(next(line for line in out if line.startswith("END ")))]


def test_heaviest_policy_name():
    # The policy of Longest queue is `HEAVIEST`; `LONGEST` stays the name of the lookup rule.
    spec = spec_of(policy="HEAVIEST", lookup="LONGEST", features={"longest": {"count": "BYTES", "tie": "HIGH"}})
    text = describe_spec(spec)
    assert "The scheduling policy is `HEAVIEST`" in text and "The lookup rule is `LONGEST`" in text


def test_filtered_packets_begin_and_join_no_train():
    # DENY 10.0.0.1/32, NEXT. The port checks the packet that it takes before it forms a train: #1 is filtered.
    # It takes #2, which is not filtered and becomes a lead; of the other queued packets, #3 would be filtered, so it
    # does not join, and #4 follows (ANY, at most 200 bytes, max 2). The train takes (100 + 100) / 100 = 2 ticks.
    # At 2 P1 takes #3, which is filtered, and finds no packet after it. The filter has the hits of #1 and #3.
    spec = spec_of(fwd=4, features={"coalesce": {"small": 200, "max": 2, "match": "ANY"},
                                    "egress": {"mode": "DENY", "again": "NEXT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        FILTER at=0 port=P1 net=10.0.0.1/32
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 FILTER_SET P1 10.0.0.1/32",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 10.0.0.1 100",
        "0 ARRIVE #4 P3 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1",
        "0 DROP #1 FILTERED", "0 SEND P1 #2", "0 SEND P1 #4",
        "2 SENT P1 #2", "2 SENT P1 #4", "2 DROP #3 FILTERED",
    ]
    assert "PORT P1 0 2 200 2 2 1 2" in out and "FILTER P1 10.0.0.1/32 2" in out


def test_followers_come_from_the_own_queue():
    # P1 is busy with #1 (300 bytes, no lead). At 1 P2 considers #2 (queue of its partner P1) and #3 (its own
    # queue): FIFO takes #2, the lead, and its follower comes from the own queue of P2: #3. P2 took one packet of
    # its partner's queue.
    spec = spec_of(features={"coalesce": {"small": 200, "max": 2, "match": "ANY"},
                             "lag": {"share": "BOTH", "when": "ALWAYS"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        BOND at=0 port=P1 with=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        END at=5
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 BONDED P1 P2",
        "0 ARRIVE #1 P3 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 ARRIVE #2 P3 10.0.0.2 100", "1 ARRIVE #3 P3 20.0.0.1 100", "1 FORWARD #2 P1", "1 FORWARD #3 P2",
        "1 SEND P2 #2", "1 SEND P2 #3",
        "3 SENT P1 #1", "3 SENT P2 #2", "3 SENT P2 #3",
    ]
    assert "PORT P2 0 2 200 0 2 1 P1 1" in out


def test_clear_all_clears_the_duplicate_count():
    # ALL: `<dups>` is a count. #2 repeats #1 and is dropped DUPLICATE; the CLEAR of P3 at 1 sets received and dups
    # back to 0; #3 arrives at 2, within the window of 3 ticks of #1, and is dropped DUPLICATE: received 1, dups 1.
    spec = spec_of(features={"dedup": {"window": 3, "count": "ANY", "ports": "ANY"},
                             "clear": {"fields": "ALL", "when": "NOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        CLEAR at=1 port=P3
        PACKET at=2 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=3
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.1 100",
        "0 DROP #2 DUPLICATE", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 CLEARED P3",
        "2 ARRIVE #3 P3 10.0.0.1 100", "2 DROP #3 DUPLICATE",
    ]
    assert "PORT P3 1 0 0 0 0 1 1" in out and "PORT P1 0 1 100 0 1 0 -" in out


def test_top_talkers_arrived_counts_a_collision():
    # ARRIVED: a packet counts when its PACKET command takes effect, also #2, which collides with the busy P1 and has
    # no ARRIVE event. Total 400 bytes: shares 75 and 25.
    spec = spec_of(features={"halfduplex": {"mode": "DROP", "hold": 1, "release": "ALL"},
                             "toptalkers": {"count": "ARRIVED", "key": "SOURCE", "top": 3}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=1 in=P1 src=2.2.2.2 dst=10.0.0.2 size=100 prio=2
        END at=4
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1",
                           "0 SEND P1 #1", "1 DROP #2 COLLISION", "3 SENT P1 #1"]
    assert out[-2:] == ["TOP 1.1.1.1 300 1 75", "TOP 2.2.2.2 100 1 25"]


def test_route_log_moves_of_a_recursive_route():
    # MOVES: a recursive route goes to no port, so the port that counts is the one that its last ROUTE_SET named:
    # the ROUTE command of 1 names P1 again and is no set; that of 2 names P3 and is one. 10.0.0.0/8: 2 sets, the
    # last at 2.
    spec = spec_of(features={"recursive": {"resolve": "RULE", "miss": "NEXT"}, "routelog": {"count": "MOVES"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 via=20.0.0.1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        ROUTE at=1 net=10.0.0.0/8 port=P1 via=20.0.0.1
        ROUTE at=2 net=10.0.0.0/8 port=P3 via=20.0.0.1
        END at=3
    """)
    assert out[-3:] == ["ROUTE 10.0.0.0/8 - 0 20.0.0.1 2 2 0", "ROUTE 20.0.0.0/8 P2 0 - 1 0 0", "ROUTES 3 0"]


def test_policy_route_wakes_and_parks():
    # Both ports fall asleep at 1. At 2 the policy route sends #1 to P2: P2 wakes (as when a route to it is found),
    # then #1 is checked by Neighbor resolution and parked. P2 is IDLE from the sending step of 3; the resolution
    # ends at 4 and #1 enters the queue and is sent. P2 is idle with an empty queue at the tally steps of 5 and 6.
    spec = spec_of(ports=2, features={"pbr": {"pick": "FIRST", "down": "SKIP"},
                                      "sleep": {"idle": 2, "wake": 1, "wake_on": "ROUTE"},
                                      "arp": {"delay": 2, "life": 10, "limit": 3, "refresh": "USE"}})
    out = run(spec, """
        POLICY at=0 src=1.1.1.0/24 port=P2
        PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
        END at=7
    """)
    assert events(out) == [
        "0 POLICY_SET 1.1.1.0/24 P2", "1 SLEEP P1", "1 SLEEP P2",
        "2 ARRIVE #1 P1 9.9.9.9 100", "2 POLICY #1 P2", "2 WAKE P2", "2 PARK #1 P2", "2 RESOLVE P2 9.9.9.9",
        "4 RESOLVED P2 9.9.9.9", "4 FORWARD #1 P2", "4 SEND P2 #1",
        "5 SENT P2 #1", "6 SLEEP P2",
    ]


def test_policy_route_to_a_draining_port():
    # AVOID leaves out routes, but a policy route is no route: #1 asks to enter the queue of the OFF port P2 and is
    # dropped DRAINED.
    spec = spec_of(ports=2, features={"pbr": {"pick": "FIRST", "down": "SKIP"}, "drain": {"routes": "AVOID"}})
    out = run(spec, """
        POLICY at=0 src=1.1.1.0/24 port=P2
        DRAIN at=0 port=P2
        PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
        END at=2
    """)
    assert events(out) == ["0 POLICY_SET 1.1.1.0/24 P2", "0 DRAIN P2", "0 OFF P2", "1 ARRIVE #1 P1 9.9.9.9 100",
                           "1 POLICY #1 P2", "1 DROP #1 DRAINED"]


def test_copy_stays_queued_at_a_down_port_under_flush_and_avoid():
    # FLUSH and AVOID: no route leads to the DOWN port P2, but the copy #2 enters its queue and stays queued; P2
    # sends it once UP makes it IDLE.
    spec = spec_of(features={"linkdown": {"queue": "FLUSH", "routes": "AVOID"},
                             "mirror": {"when": "ARRIVE", "prio": "LOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P3
        MIRROR at=0 from=P1 to=P2
        DOWN at=0 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        UP at=2 port=P2
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P3", "0 MIRROR_SET P1 P2", "0 LINK_DOWN P2", "0 ARRIVE #1 P1 10.0.0.1 100",
        "0 COPY #2 #1", "0 FORWARD #2 P2", "0 FORWARD #1 P3", "0 SEND P3 #1",
        "1 SENT P3 #1", "2 LINK_UP P2", "2 SEND P2 #2", "3 SENT P2 #2",
    ]


def test_partner_takes_at_its_own_slot():
    # ROUND with 3 ports: tick 0 belongs to P1. P1 takes #1 from the queue of its partner P2 at its own tick, and #1
    # gets P1 as its out port.
    spec = spec_of(features={"slots": {"cycle": "ROUND", "width": 1}, "lag": {"share": "BOTH", "when": "ALWAYS"}})
    out = run(spec, """
        ROUTE at=0 net=20.0.0.0/8 port=P2
        BOND at=0 port=P1 with=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        END at=2
    """)
    assert events(out) == ["0 ROUTE_SET 20.0.0.0/8 P2", "0 BONDED P1 P2", "0 ARRIVE #1 P3 20.0.0.1 100",
                           "0 FORWARD #1 P2", "0 SEND P1 #1", "1 SENT P1 #1"]
    assert "PACKET #1 SENT P3 P1 1 0" in out and "PORT P1 0 1 100 0 1 0 P2 1" in out


def test_aged_drop_makes_a_tick_active():
    # #2 waits in the queue of P1 (room 600 - 500) while #1 (5 ticks) is sent; its wait reaches 4 at the tally step
    # of 3, where it is dropped AGED before the counts are taken: tick 3 is active. Ticks 1 and 2 write no event and
    # are not active.
    spec = spec_of(features={"aging": {"limit": 4, "scope": "ALL"},
                             "timeline": {"when": "ACTIVE", "unit": "PACKETS"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=500 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=6
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 500", "0 ARRIVE #2 P3 10.0.0.2 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1", "0 TICK 0 1 1",
        "3 DROP #2 AGED", "3 TICK 0 0 1",
        "5 SENT P1 #1", "5 TICK 0 0 0",
    ]


def test_top_talkers_sent_reads_the_translated_source():
    # SENT reads the source address of a packet when it is sent, after it was translated on the outside port P1.
    spec = spec_of(features={"nat": {"size": 2, "idle": 3, "full": "DROP", "inbound": "ANY"},
                             "toptalkers": {"count": "SENT", "key": "SOURCE", "top": 3}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        OUTSIDE at=0 port=P1
        PACKET at=0 in=P2 src=10.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=4
    """)
    assert events(out)[:7] == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 NAT_OUTSIDE P1", "0 ARRIVE #1 P2 10.0.0.1 100",
                               "0 NAT #1 100.64.0.1", "0 FORWARD #1 P1", "0 SEND P1 #1", "1 SENT P1 #1"]
    assert out[-1] == "TOP 100.64.0.1 100 1 100"


def test_warmup_acts_on_the_lead_before_the_followers():
    # RUN, cold 3: P1 is cold from the tally step of 2. At 3 it begins the train #1 + #2: k = 200 / 100 = 2. The
    # warm-up rule acts on the lead first: 2 + 1 ticks, and #2 is still queued, so P1 stays cold; the SEND of #2 adds
    # 1 more: 4 ticks, sent at 7, and the queue is empty then, so P1 is warm. Slowed 2.
    spec = spec_of(features={"coalesce": {"small": 200, "max": 2, "match": "DST"},
                             "warmup": {"cold": 3, "extra": 1, "which": "RUN"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=3 in=P2 src=1.1.1.1 dst=2.2.2.2 size=100 prio=1
        PACKET at=3 in=P3 src=1.1.1.1 dst=2.2.2.2 size=100 prio=1
        END at=9
    """)
    assert events(out) == ["0 ROUTE_SET 0.0.0.0/0 P1", "3 ARRIVE #1 P2 2.2.2.2 100", "3 ARRIVE #2 P3 2.2.2.2 100",
                           "3 FORWARD #1 P1", "3 FORWARD #2 P1", "3 SEND P1 #1", "3 SEND P1 #2",
                           "7 SENT P1 #1", "7 SENT P1 #2"]
    assert "PORT P1 0 2 200 0 4 1 2" in out


def test_quota_line_keeps_the_source_at_creation():
    # The source of #1 is translated to 100.64.0.1 on the outside port P2, but its QUOTA line has the source
    # address that it had when it was created; SENT: its 100 bytes count once it was sent.
    spec = spec_of(features={"nat": {"size": 2, "idle": 5, "full": "DROP", "inbound": "ANY"},
                             "quota": {"quota": 600, "count": "SENT", "edge": "HARD"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        OUTSIDE at=0 port=P2
        PACKET at=1 in=P1 src=10.0.0.1 dst=20.0.0.1 size=100 prio=1
        END at=4
    """)
    assert "1 NAT #1 100.64.0.1" in out and "QUOTA 10.0.0.1 100 0" in out


def test_oneway_bundle_with_a_down_first_port():
    # ONEWAY: only the first port P1 takes packets of the queue of P2. While P1 is DOWN, #1 waits in its queue: P2
    # does not take it. P1 sends it once UP makes it IDLE. With P2 DOWN instead, P1 takes #2 from the queue of P2.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                             "lag": {"share": "ONEWAY", "when": "ALWAYS"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        BOND at=0 port=P1 with=P2
        DOWN at=0 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        UP at=2 port=P1
        END at=4
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 BONDED P1 P2", "0 LINK_DOWN P1",
                           "0 ARRIVE #1 P3 10.0.0.1 100", "0 FORWARD #1 P1", "2 LINK_UP P1", "2 SEND P1 #1",
                           "3 SENT P1 #1"]
    out = run(spec, """
        ROUTE at=0 net=20.0.0.0/8 port=P2
        BOND at=0 port=P1 with=P2
        DOWN at=0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
        END at=2
    """)
    assert events(out) == ["0 ROUTE_SET 20.0.0.0/8 P2", "0 BONDED P1 P2", "0 LINK_DOWN P2",
                           "0 ARRIVE #1 P3 20.0.0.2 100", "0 FORWARD #1 P2", "0 SEND P1 #1", "1 SENT P1 #1"]


def test_novia_drop_pins_no_flow():
    # The via address 30.0.0.1 of 10.0.0.0/8 has no via route at 0: #1 is dropped NOVIA and pins no flow. Once
    # 30.0.0.0/8 goes to P2, #2 takes the recursive route, goes to P2 and pins its flow: 1 pin made, none used.
    spec = spec_of(features={"recursive": {"resolve": "RULE", "miss": "DROP"},
                             "pinning": {"idle": 6, "refresh": "USE", "change": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 via=30.0.0.1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        ROUTE at=2 net=30.0.0.0/8 port=P2
        PACKET at=3 in=P3 src=1.1.1.2 dst=10.0.0.1 size=100 prio=2
        END at=5
    """)
    assert "0 DROP #1 NOVIA" in out and "3 VIA #2 P2" in out and out[-1] == "PINNED 1 0"


def test_smoke_trains_and_bundles():
    smoke(["coalesce", "egress", "lag", "clear", "dedup", "halfduplex", "toptalkers", "recursive", "routelog",
           "pbr", "pinning", "arp", "sleep", "drain", "linkdown", "mirror", "slots", "timeline", "aging", "nat",
           "longest", "starve", "llq", "wfq", "hybrid", "lifo", "budget", "warmup", "routeage", "unroute", "hogdrop",
           "reserve"], n_specs=6, n_workloads=8)
