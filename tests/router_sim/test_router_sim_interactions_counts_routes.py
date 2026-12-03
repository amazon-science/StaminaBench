"""Hand-derived tests of rules where two features meet, most of them about the counts of the PORT lines and the
routes that packets take: what Congestion marks, Link bundles and Port budgets count when another rule moves a packet,
null, recursive and source routes, VLANs and fragments, and the order of the events of trains, wakes and cut-through.
The expected lines follow from the texts."""

from router_sim_helpers import run, spec_of


def events(out):
    return out[:out.index(next(line for line in out if line.startswith("END ")))]


def test_ecn_counts_the_bytes_right_before_the_entry():
    # ENTER, mark 300: P1 is sending #1 (300 bytes) and its queue is empty. #2 (priority 1, ECN-capable) enters and
    # stops P1, which puts #1 back in the queue; right before #2 entered, the queue held 0 bytes, so #2 is not
    # marked.
    spec = spec_of(features={"preempt": {"lower": "LOWER", "resume": "RESTART"},
                             "ecn": {"when": "ENTER", "mark": 300, "full": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1 ecn=1
        END at=4
    """)
    assert events(out)[:6] == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 300", "0 FORWARD #1 P1",
                               "0 SEND P1 #1", "1 ARRIVE #2 P3 10.0.0.2 100", "1 FORWARD #2 P1"]
    assert "1 PREEMPT P1 #1" in out and not any(" MARKED " in line for line in out)
    assert any(line.startswith("PACKET #2 ") and line.endswith(" 0") for line in out)


def test_taken_counts_a_follower_that_went_back():
    # The train #1 + #2 of P1 is cut short at 1 by the DOWN command: #1 is dropped DOWN and #2 goes back to the queue
    # of P1 (KEEP). P2, bonded with P1 right after, takes #2 from the queue of its partner: taken 1.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                             "coalesce": {"small": 200, "max": 2, "match": "DST"},
                             "lag": {"share": "BOTH", "when": "ALWAYS"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=101 prio=2
        DOWN at=1 port=P1
        BOND at=1 port=P1 with=P2
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.1 101",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1", "0 SEND P1 #2",
        "1 LINK_DOWN P1", "1 DROP #1 DOWN", "1 BONDED P1 P2", "1 SEND P2 #2",
        "3 SENT P2 #2",
    ]
    assert "PORT P2 0 1 101 0 2 0 0 P1 1" in out


def test_most_counts_followers_that_go_back_when_the_link_goes_down():
    # The train #1 + #2 + #3 leaves the queue empty; #4 and #5 enter at 1. The DOWN command at 2 drops #1, and #2 and
    # #3 go back: the queue holds 4 packets, the most of P1.
    spec = spec_of(fwd=4, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                                    "coalesce": {"small": 200, "max": 3, "match": "DST"},
                                    "qlimit": {"max": 6, "scope": "QUEUE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=101 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=102 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=50 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=51 prio=2
        DOWN at=2 port=P1
        END at=4
    """)
    assert "2 DROP #1 DOWN" in out and "PORT P1 0 0 0 1 2 2 2 4" in out


def test_null_command_brings_an_expired_route_back():
    # Life 8 from the set tick 0: the route expires at 8. The NULL command at 9 sets it again as a null route: #1
    # takes it and is dropped NULLED, and the route expires again at 9 + 8.
    spec = spec_of(features={"blackhole": {"reply": "NONE"}, "routeage": {"life": 8, "refresh": "SET"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NULL at=9 net=10.0.0.0/8
        PACKET at=9 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=18
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "8 ROUTE_EXPIRED 10.0.0.0/8", "9 ROUTE_SET 10.0.0.0/8 null",
                           "9 ARRIVE #1 P2 10.0.0.1 100", "9 DROP #1 NULLED", "17 ROUTE_EXPIRED 10.0.0.0/8"]


def test_marked_counts_marks_by_the_out_port_at_the_mark():
    # #4 (ECN-capable) enters the queue of P1 while it holds 200 bytes (#3): it is marked, with P1 as its out port.
    # The CLEAR of P1 at 2 sets its counts back to 0. P2 takes #3 at 1 and #4 at 3 from the queue of its partner:
    # the mark stays counted at P1, so after the clear both ports have 0 marked packets.
    spec = spec_of(features={"ecn": {"when": "ENTER", "mark": 200, "full": "DROP"},
                             "lag": {"share": "BOTH", "when": "ALWAYS"}, "clear": {"fields": "ALL", "when": "NOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        BOND at=0 port=P1 with=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=600 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2 ecn=1
        CLEAR at=2 port=P1
        END at=7
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 BONDED P1 P2",
        "0 ARRIVE #1 P3 10.0.0.1 600", "0 ARRIVE #2 P3 20.0.0.1 100", "0 FORWARD #1 P1", "0 FORWARD #2 P2",
        "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 ARRIVE #3 P3 10.0.0.2 200", "1 ARRIVE #4 P3 10.0.0.3 100", "1 FORWARD #3 P1",
        "1 FORWARD #4 P1", "1 MARKED #4", "1 SEND P2 #3",
        "2 CLEARED P1", "3 SENT P2 #3", "3 SEND P2 #4", "4 SENT P2 #4", "6 SENT P1 #1",
    ]
    assert "PORT P1 0 1 600 0 4 0 P2 0 2" in out and "PORT P2 0 3 400 0 4 0 P1 2 -" in out


def test_partner_packets_that_do_not_fit_stall_no_port():
    # Rate 200, SKIP, budget 600 per window of 5 ticks. At 1 P1 has used 200 and considers only #3 of the queue of
    # its partner: 200 + 500 > 600, so it takes nothing, and it is not stalled, as its own queue is empty. From 3,
    # P2 is IDLE with #3 in its own queue and used 600: it is stalled at 3 and 4. At 5 the used bytes are 0 and P1,
    # first in port order, takes #3 from the queue of P2 (3 ticks).
    spec = spec_of(rate=200, features={"budget": {"budget": 600, "window": 5, "count": "SEND", "over": "SKIP"},
                                       "lag": {"share": "BOTH", "when": "ALWAYS"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        BOND at=0 port=P1 with=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=600 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.2 size=500 prio=2
        END at=9
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 BONDED P1 P2",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 20.0.0.1 600", "0 FORWARD #1 P1", "0 FORWARD #2 P2",
        "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P1 #1", "1 ARRIVE #3 P3 20.0.0.2 500", "1 FORWARD #3 P2",
        "3 SENT P2 #2", "5 SEND P1 #3", "8 SENT P1 #3",
    ]
    assert "PORT P1 0 2 700 0 4 500 0 P2 1" in out and "PORT P2 0 1 600 0 3 0 2 P1 0" in out


def test_late_lead_before_the_followers():
    # #1 (600 bytes) is sent from 0 to 6. The train #2 + #3 (priority 1, target 3) begins at 6 and is sent at 8: the
    # delay is 8 for both, so both are late, and the LATE event of the lead comes before the SENT of the follower.
    spec = spec_of(buffer=800, fwd=4, features={
        "coalesce": {"small": 200, "max": 2, "match": "DST"},
        "sla": {"target1": 3, "target2": 6, "target3": 6, "start": "CREATED", "side": "OUT"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=600 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        END at=10
    """)
    assert events(out)[-7:] == ["6 SENT P1 #1", "6 SEND P1 #2", "6 SEND P1 #3", "8 SENT P1 #2", "8 LATE #2 8",
                                "8 SENT P1 #3", "8 LATE #3 8"]


def test_backpressure_looks_at_the_via_port():
    # #1 fills the queue of P2 with 300 bytes. #2 takes the recursive route 10.0.0.0/8, whose via address gives P2:
    # backpressure looks at the queue of P2, not at that of P1, the port of the ROUTE command, and holds #2.
    spec = spec_of(features={"backpressure": {"high": 300, "slot": "USED", "order": "KEEP"},
                             "recursive": {"resolve": "RULE", "miss": "NEXT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 via=20.0.0.1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.9 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=2
    """)
    assert "0 VIA #2 P2" in out and "0 HELD #2 P2" in out


def test_group_packets_ignore_the_vlans_of_their_out_ports():
    # VLANs DROP: #1 (VLAN 2) arrives on P3, which joined VLAN 2; it goes to the member port P1 of its group, which
    # is a member of VLAN 1 only, but it takes no route, so the VLAN check of the out port does not act on it.
    spec = spec_of(features={"vlan": {"start": "ONE", "miss": "DROP"},
                             "multicast": {"inport": "SKIP", "empty": "DROP"}})
    out = run(spec, """
        JOINVLAN at=0 port=P3 vlan=2
        JOIN at=0 group=224.0.0.1 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=224.0.0.1 size=100 prio=2 vlan=2
        END at=2
    """)
    assert events(out) == ["0 VLAN_JOIN P3 2", "0 JOINED 224.0.0.1 P1", "0 ARRIVE #1 P3 224.0.0.1 100",
                           "0 FORWARD #1 P1", "0 SEND P1 #1", "1 SENT P1 #1"]


def shaper_budget_spec(skip, over):
    return spec_of(features={"shaper": {"burst": 300, "fill": 50, "skip": skip},
                             "budget": {"budget": 500, "window": 5, "count": "SEND", "over": over}})


def test_credit_and_budget_both_skip():
    # SKIP and SKIP: #1 (600) is larger than the credit 300 and does not fit the budget 500, so it is no packet that
    # the port may send by either rule: P1 is neither held nor stalled. #2 (400) alone would be larger than the credit
    # and fit the budget: held. PORT fields: credit, held, used, stalled.
    out = run(shaper_budget_spec("SKIP", "SKIP"), """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=600 prio=2
        END at=3
    """)
    assert "PORT P1 0 0 0 0 0 300 0 0 0" in out
    out = run(shaper_budget_spec("SKIP", "SKIP"), """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=400 prio=2
        END at=3
    """)
    assert "PORT P1 0 0 0 0 0 300 3 0 0" in out


def test_credit_and_budget_hold_and_skip():
    # HOLD and budget SKIP: the port passes over #1, which does not fit the budget, finds no packet and is stalled in
    # the sending steps of 0, 1 and 2, and not held. HOLD and WAIT: the credit is checked first, so it is held and not
    # stalled.
    workload = """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=600 prio=2
        END at=3
    """
    assert "PORT P1 0 0 0 0 0 300 0 0 3" in run(shaper_budget_spec("HOLD", "SKIP"), workload)
    assert "PORT P1 0 0 0 0 0 300 3 0 0" in run(shaper_budget_spec("HOLD", "WAIT"), workload)


def test_purge_keeps_the_fragments():
    # MTU 200 at P1: #2 (300) is split into #2 (200) and the fragment #3 (100). The UNROUTE command of 1 drops the
    # queued #2, whose route is 10.0.0.0/8, but #3 has no route and stays queued; it is sent after #1.
    spec = spec_of(features={"unroute": {"queued": "PURGE"}, "fragment": {"pieces": "FULL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MTU at=0 port=P1 mtu=200
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
        UNROUTE at=1 net=10.0.0.0/8
        END at=4
    """)
    assert events(out) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MTU_SET P1 200", "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.2 300",
        "0 FORWARD #1 P1", "0 FRAGMENT #2 2", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 SEND P1 #1",
        "1 ROUTE_GONE 10.0.0.0/8", "1 DROP #2 WITHDRAWN",
        "2 SENT P1 #1", "2 SEND P1 #3", "3 SENT P1 #3",
    ]


def test_preempt_comes_before_the_mark():
    # #2 (200 bytes) waits in the queue of P1 while it sends #1 (priority 3). #3 (priority 1, ECN-capable) enters:
    # the queue held 200 bytes right before, so #3 is marked, and the PREEMPT event comes first.
    spec = spec_of(features={"preempt": {"lower": "LOWER", "resume": "RESTART"},
                             "ecn": {"when": "ENTER", "mark": 200, "full": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1 ecn=1
        END at=3
    """)
    assert events(out)[6:10] == ["1 ARRIVE #3 P3 10.0.0.3 100", "1 FORWARD #3 P1", "1 PREEMPT P1 #1", "1 MARKED #3"]


def test_source_route_leaves_out_draining_ports():
    # AVOID: the only route of the source 1.1.1.1 goes to the draining P2, so the source lookup leaves it out as the
    # Routes rules do: #1 has no source route and is dropped SPOOFED.
    spec = spec_of(features={"rpf": {"mode": "LOOSE", "default": "USE"}, "drain": {"routes": "AVOID"}})
    out = run(spec, """
        ROUTE at=0 net=1.0.0.0/8 port=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        DRAIN at=0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=2
    """)
    assert events(out) == ["0 ROUTE_SET 1.0.0.0/8 P2", "0 ROUTE_SET 10.0.0.0/8 P1", "0 DRAIN P2",
                           "0 ARRIVE #1 P3 10.0.0.1 100", "0 DROP #1 SPOOFED", "0 OFF P2"]


def test_followers_ignore_the_low_latency_order():
    # The low-latency queue makes #1 (priority 1) the lead; the follower is found in queue order: #2 (priority 3),
    # although the low-latency queue would take #3 (priority 1) before it. #3 is sent alone after the train.
    spec = spec_of(fwd=4, features={"llq": {"burst": 2, "other": "POLICY"},
                                    "coalesce": {"small": 200, "max": 2, "match": "ANY"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=3
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
        END at=4
    """)
    assert events(out)[-6:] == ["0 SEND P1 #1", "0 SEND P1 #2", "2 SENT P1 #1", "2 SENT P1 #2", "2 SEND P1 #3",
                                "3 SENT P1 #3"]


def sleep_spec(**features):
    return spec_of(ports=2, features={"sleep": {"idle": 2, "wake": 1, "wake_on": "ROUTE"}, **features})


def test_vlan_drop_wakes_no_port():
    # Both ports fall asleep at 1. #1 (VLAN 2) arrives on P1, a member of VLAN 2; its route goes to P2, a member of
    # VLAN 1 only, so it is dropped VLAN before the wake: P2 does not wake.
    out = run(sleep_spec(vlan={"start": "ONE", "miss": "DROP"}), """
        ROUTE at=0 net=10.0.0.0/8 port=P2
        JOINVLAN at=0 port=P1 vlan=2
        PACKET at=5 in=P1 src=10.1.1.1 dst=10.2.2.2 size=100 prio=2 vlan=2
        END at=7
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P2", "0 VLAN_JOIN P1 2", "1 SLEEP P1", "1 SLEEP P2",
                           "5 ARRIVE #1 P1 10.2.2.2 100", "5 DROP #1 VLAN"]


def test_oversize_drop_after_the_wake():
    # The tunnel acts after the wake: P2 wakes for #1 (280 + 60 > 300), which is then dropped OVERSIZE. P2 is IDLE from
    # the sending step of 6, idle and empty at the tally steps of 6 and 7, and falls asleep again at 7.
    out = run(sleep_spec(tunnel={"max": 300, "over": "DROP"}), """
        ROUTE at=0 net=10.0.0.0/8 port=P2 tunnel=60
        PACKET at=5 in=P1 src=10.1.1.1 dst=10.0.0.1 size=280 prio=2
        END at=8
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P2", "1 SLEEP P1", "1 SLEEP P2", "5 ARRIVE #1 P1 10.0.0.1 280",
                           "5 WAKE P2", "5 DROP #1 OVERSIZE", "7 SLEEP P2"]


def test_no_cut_through_at_a_paused_port():
    # ALL: P1 is paused at 0 and 1, so #1 does not cut through and waits; P1 sends it at 2.
    spec = spec_of(features={"pause": {"prios": "ALL", "again": "EXTEND"},
                             "cutthrough": {"extra": 0, "size": 300, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PAUSE at=0 port=P1 ticks=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=4
    """)
    assert events(out) == ["0 ROUTE_SET 10.0.0.0/8 P1", "0 PAUSED P1 2", "0 ARRIVE #1 P3 10.0.0.1 100",
                           "0 FORWARD #1 P1", "2 SEND P1 #1", "3 SENT P1 #1"]


def test_a_late_packet_may_cut_through():
    # fwd 2: #5 (due 1) is forwarded at 2, after its due tick, and cuts through at the idle P1 in the forwarding
    # step: the due ticks are checked only at the start of the sending step, so it is not dropped LATE.
    spec = spec_of(features={"deadline": {"late": "DROP", "tie": "QUEUE"},
                             "cutthrough": {"extra": 0, "size": 300, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.3 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.4 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2 due=1
        END at=5
    """)
    assert "2 FORWARD #5 P1" in out and "2 SEND P1 #5" in out and not any("LATE" in line for line in out)
