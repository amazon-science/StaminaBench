"""Policy routes (pbr) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    POLICY at=0 src=10.0.0.0/8 port=P2
    POLICY at=0 src=10.1.0.0/16 port=P3
    POLICY at=0 src=10.2.0.0/16 port=P4
    PACKET at=0 in=P1 src=10.1.0.5 dst=9.9.9.9 size=100 prio=2
    PACKET at=0 in=P1 src=20.0.0.1 dst=9.9.9.9 size=100 prio=2
    DOWN at=1 port=P2
    PACKET at=1 in=P1 src=10.1.0.6 dst=9.9.9.9 size=100 prio=2
    POLICY at=2 src=10.0.0.0/8 port=P3
    PACKET at=2 in=P1 src=10.9.0.1 dst=9.9.9.9 size=100 prio=2
    END at=4
"""


def linkdown_spec(pick, down):
    return spec_of(features={"linkdown": {"queue": "KEEP", "routes": "AVOID"}, "pbr": {"pick": pick, "down": down}})


def test_pbr_first_skip():
    # 3 ports: the POLICY for P4 fails. #1 (from 10.1.0.5) matches both policy routes, and FIRST takes 10.0.0.0/8
    # (P2): no route is looked up, so 0.0.0.0/0 has no hit for it. #2 matches none and takes its route. At 1, P2 is
    # DOWN, SKIP leaves 10.0.0.0/8 out, and #3 takes 10.1.0.0/16 (P3). At 2 the POLICY moves 10.0.0.0/8 to P3; it keeps
    # its place and its hit, and #4 takes it.
    out = run(linkdown_spec("FIRST", "SKIP"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 POLICY_SET 10.0.0.0/8 P2", "0 POLICY_SET 10.1.0.0/16 P3",
        "0 POLICY_FAILED 10.2.0.0/16", "0 ARRIVE #1 P1 9.9.9.9 100", "0 ARRIVE #2 P1 9.9.9.9 100",
        "0 POLICY #1 P2", "0 FORWARD #1 P2", "0 FORWARD #2 P1", "0 SEND P1 #2", "0 SEND P2 #1",
        "1 SENT P1 #2", "1 SENT P2 #1", "1 LINK_DOWN P2", "1 ARRIVE #3 P1 9.9.9.9 100", "1 POLICY #3 P3",
        "1 FORWARD #3 P3", "1 SEND P3 #3",
        "2 SENT P3 #3", "2 POLICY_SET 10.0.0.0/8 P3", "2 ARRIVE #4 P1 9.9.9.9 100", "2 POLICY #4 P3",
        "2 FORWARD #4 P3", "2 SEND P3 #4",
        "3 SENT P3 #4",
        "END 4",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 SENT P1 P1 1 0", "PACKET #3 SENT P1 P3 2 0",
        "PACKET #4 SENT P1 P3 3 0",
        "PORT P1 4 1 100 0 1 0", "PORT P2 0 1 100 0 1 3", "PORT P3 0 2 200 0 2 0",
        "ROUTE 0.0.0.0/0 P1 1",
        "PBR 10.0.0.0/8 P3 2", "PBR 10.1.0.0/16 P3 1",
    ]


def test_pbr_longest():
    # LONGEST: #1 and #3 take 10.1.0.0/16 (P3), whatever its place in the list; #4 matches only 10.0.0.0/8.
    out = run(linkdown_spec("LONGEST", "SKIP"), WORKLOAD)
    assert out[6:11] == ["0 POLICY #1 P3", "0 FORWARD #1 P3", "0 FORWARD #2 P1", "0 SEND P1 #2", "0 SEND P3 #1"]
    assert out[-2:] == ["PBR 10.0.0.0/8 P3 1", "PBR 10.1.0.0/16 P3 2"]


def test_pbr_use_down_port():
    # USE: at 1, 10.0.0.0/8 still gives P2, which is DOWN: #3 waits in its queue (wait 3 at the end), though the
    # routes of Link failures under AVOID leave out DOWN ports.
    out = run(linkdown_spec("FIRST", "USE"), WORKLOAD)
    assert "1 POLICY #3 P2" in out and "1 FORWARD #3 P2" in out
    assert "PACKET #3 QUEUED P1 P2 - 3" in out and "PBR 10.0.0.0/8 P3 3" in out


def test_pbr_held_by_backpressure():
    # high 200. Tick 0: #1 goes to P2 by its policy route and enters (P2 holds 0 bytes); #2 too, but P2 holds 300
    # bytes: it is held and stays waiting; #3 waits (fwd 2). Tick 1: P2 sends #1 (3 ticks), so #2 enters; #3 is held
    # (#2's 200 bytes). It is held at 2 and 3 too (the forwarding step comes before the sending step), and enters at 4.
    # Every time the forwarding step takes a packet, the policy route gives its port again: 7 hits.
    spec = spec_of(features={"backpressure": {"high": 200, "slot": "USED", "order": "KEEP"},
                             "pbr": {"pick": "FIRST", "down": "SKIP"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        POLICY at=0 src=10.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=10.0.0.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P1 src=10.0.0.1 dst=9.9.9.2 size=200 prio=2
        PACKET at=0 in=P1 src=10.0.0.1 dst=9.9.9.3 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 POLICY_SET 10.0.0.0/8 P2", "0 ARRIVE #1 P1 9.9.9.1 300",
        "0 ARRIVE #2 P1 9.9.9.2 200", "0 ARRIVE #3 P1 9.9.9.3 100", "0 POLICY #1 P2", "0 FORWARD #1 P2",
        "0 POLICY #2 P2", "0 HELD #2 P2", "0 SEND P2 #1",
        "1 POLICY #2 P2", "1 FORWARD #2 P2", "1 POLICY #3 P2", "1 HELD #3 P2",
        "2 POLICY #3 P2", "2 HELD #3 P2",
        "3 SENT P2 #1", "3 POLICY #3 P2", "3 HELD #3 P2", "3 SEND P2 #2",
        "4 POLICY #3 P2", "4 FORWARD #3 P2",
        "END 5",
        "PACKET #1 SENT P1 P2 3 0 0", "PACKET #2 SENDING P1 P2 - 3 1", "PACKET #3 QUEUED P1 P2 - 5 3",
        "PORT P1 3 0 0 0 0", "PORT P2 0 1 300 0 5", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 0",
        "PBR 10.0.0.0/8 P2 7",
    ]


def test_pbr_before_groups_and_no_null():
    # A policy route acts before Groups: #1 to the group 224.0.0.5 goes to P3 by its source, with no replica. #2 from
    # another source goes to both members (P1 and P2, it arrived on P3). #3, from 10.0.0.2, would take the null route
    # 9.0.0.0/8, but its policy route sends it to P3: it is not dropped.
    spec = spec_of(features={"blackhole": {"reply": "NONE"}, "pbr": {"pick": "FIRST", "down": "SKIP"},
                             "multicast": {"empty": "DROP", "inport": "SKIP"}})
    out = run(spec, """
        NULL at=0 net=9.0.0.0/8
        POLICY at=0 src=10.0.0.0/8 port=P3
        JOIN at=0 group=224.0.0.5 port=P1
        JOIN at=0 group=224.0.0.5 port=P2
        PACKET at=0 in=P3 src=10.0.0.1 dst=224.0.0.5 size=100 prio=2
        PACKET at=0 in=P3 src=20.0.0.1 dst=224.0.0.5 size=100 prio=2
        PACKET at=1 in=P3 src=10.0.0.2 dst=9.0.0.1 size=100 prio=2
        END at=3
    """)
    assert out[:12] == [
        "0 ROUTE_SET 9.0.0.0/8 null", "0 POLICY_SET 10.0.0.0/8 P3", "0 JOINED 224.0.0.5 P1",
        "0 JOINED 224.0.0.5 P2", "0 ARRIVE #1 P3 224.0.0.5 100", "0 ARRIVE #2 P3 224.0.0.5 100",
        "0 POLICY #1 P3", "0 FORWARD #1 P3", "0 REPLICA #3 #2", "0 FORWARD #2 P1", "0 FORWARD #3 P2",
        "0 SEND P1 #2",
    ]
    assert "1 POLICY #4 P3" in out and "1 FORWARD #4 P3" in out
    assert "ROUTE 9.0.0.0/8 null 0" in out and "PBR 10.0.0.0/8 P3 2" in out


def test_pbr_smoke_and_witnesses():
    smoke(["pbr"])
    smoke(["pbr", "linkdown", "backpressure", "vlan", "arp", "ecmp", "spill", "blackhole", "sleep", "drain",
           "unroute", "routecache", "multicast", "tunnel"], n_specs=10)
    found = witnessed_changes("pbr")
    print(found)
    assert found.get("add", 0) >= 7, found
