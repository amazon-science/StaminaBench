"""Groups on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_multicast_skip_drop():
    # The second JOIN of P3 fails (already a member), and so do the JOIN of 10.0.0.1 (not a group address) and the
    # JOIN of P4 (3 ports). #1 (in P1) goes to P2 and its replica #4 to P3: the replica is created before #1 asks to
    # enter a queue, and takes the next number after the packets of the PACKET commands. #2 arrived on P3, a member,
    # which SKIP leaves out: it goes to P2 alone. fwd 2: #3 waits; at 1 its group has no member and it is dropped
    # NOGROUP. P2 leaves at 1, so #5, whose in port P3 is the only member, has no out port either. No route's hits
    # grow, and 224.0.0.2 never had a member, so it has no GROUP line.
    spec = spec_of(features={"multicast": {"inport": "SKIP", "empty": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        JOIN at=0 group=224.0.0.1 port=P2
        JOIN at=0 group=224.0.0.1 port=P3
        JOIN at=0 group=224.0.0.1 port=P3
        JOIN at=0 group=10.0.0.1 port=P1
        JOIN at=0 group=224.0.0.1 port=P4
        PACKET at=0 in=P1 src=1.1.1.1 dst=224.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=224.0.0.1 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=224.0.0.2 size=100 prio=2
        LEAVE at=1 group=224.0.0.1 port=P2
        LEAVE at=1 group=224.0.0.1 port=P2
        PACKET at=1 in=P3 src=1.1.1.1 dst=224.0.0.1 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 JOINED 224.0.0.1 P2", "0 JOINED 224.0.0.1 P3",
        "0 GROUP_FAILED 224.0.0.1 P3", "0 GROUP_FAILED 10.0.0.1 P1", "0 GROUP_FAILED 224.0.0.1 P4",
        "0 ARRIVE #1 P1 224.0.0.1 100", "0 ARRIVE #2 P3 224.0.0.1 100", "0 ARRIVE #3 P1 224.0.0.2 100",
        "0 REPLICA #4 #1", "0 FORWARD #1 P2", "0 FORWARD #4 P3", "0 FORWARD #2 P2",
        "0 SEND P2 #1", "0 SEND P3 #4",
        "1 SENT P2 #1", "1 SENT P3 #4", "1 LEFT 224.0.0.1 P2", "1 GROUP_FAILED 224.0.0.1 P2",
        "1 ARRIVE #5 P3 224.0.0.1 100", "1 DROP #3 NOGROUP", "1 DROP #5 NOGROUP", "1 SEND P2 #2",
        "2 SENT P2 #2",
        "END 5",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 SENT P3 P2 2 1", "PACKET #3 DROPPED P1 - 1 1",
        "PACKET #4 SENT P1 P3 1 0", "PACKET #5 DROPPED P3 - 1 0",
        "PORT P1 2 0 0 0 0", "PORT P2 0 2 200 0 2", "PORT P3 2 1 100 0 1",
        "ROUTE 0.0.0.0/0 P1 0",
        "GROUP 224.0.0.1 P3 2 1",
    ]


def test_multicast_keep_route_linkdown_avoid():
    # KEEP: #1 arrived on P1, a member, and goes there; P2 is DOWN and AVOID leaves it out; the replica #3 goes to P3.
    # #2 is to a group with no member: ROUTE looks up its route, 224.0.0.0/24, whose hits grow.
    spec = spec_of(ports=4, features={"linkdown": {"queue": "KEEP", "routes": "AVOID"},
                                      "multicast": {"inport": "KEEP", "empty": "ROUTE"}})
    out = run(spec, """
        ROUTE at=0 net=224.0.0.0/24 port=P4
        JOIN at=0 group=224.0.0.5 port=P3
        JOIN at=0 group=224.0.0.5 port=P1
        JOIN at=0 group=224.0.0.5 port=P2
        DOWN at=0 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=224.0.0.5 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=224.0.0.9 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 224.0.0.0/24 P4", "0 JOINED 224.0.0.5 P3", "0 JOINED 224.0.0.5 P1",
        "0 JOINED 224.0.0.5 P2", "0 LINK_DOWN P2",
        "0 ARRIVE #1 P1 224.0.0.5 100", "0 ARRIVE #2 P1 224.0.0.9 100",
        "0 REPLICA #3 #1", "0 FORWARD #1 P1", "0 FORWARD #3 P3", "0 FORWARD #2 P4",
        "0 SEND P1 #1", "0 SEND P3 #3", "0 SEND P4 #2",
        "1 SENT P1 #1", "1 SENT P3 #3", "1 SENT P4 #2",
        "END 4",
        "PACKET #1 SENT P1 P1 1 0", "PACKET #2 SENT P1 P4 1 0", "PACKET #3 SENT P1 P3 1 0",
        "PORT P1 2 1 100 0 1 0", "PORT P2 0 0 0 0 0 4", "PORT P3 0 1 100 0 1 0", "PORT P4 0 1 100 0 1 0",
        "ROUTE 224.0.0.0/24 P4 1",
        "GROUP 224.0.0.5 P1,P2,P3 1 1",
    ]


def test_multicast_fragment_cutthrough():
    # The replica #2 is created with the full size 150 before any piece asks to enter. #1 enters P2 (no MTU) and is
    # too large to cut through (100). #2 is split at P3 (MTU 100) into 100 and 50: FRAGMENT, then #2 enters and cuts
    # through, so P3 is BUSY when the fragment #3 enters.
    spec = spec_of(features={"multicast": {"inport": "SKIP", "empty": "DROP"}, "fragment": {"pieces": "FULL"},
                             "cutthrough": {"extra": 0, "size": 100, "prios": "ALL"}})
    out = run(spec, """
        MTU at=0 port=P3 mtu=100
        JOIN at=0 group=224.0.0.1 port=P2
        JOIN at=0 group=224.0.0.1 port=P3
        PACKET at=0 in=P1 src=1.1.1.1 dst=224.0.0.1 size=150 prio=2
        END at=5
    """)
    assert out == [
        "0 MTU_SET P3 100", "0 JOINED 224.0.0.1 P2", "0 JOINED 224.0.0.1 P3", "0 ARRIVE #1 P1 224.0.0.1 150",
        "0 REPLICA #2 #1", "0 FORWARD #1 P2", "0 FRAGMENT #2 2", "0 FORWARD #2 P3", "0 SEND P3 #2",
        "0 FORWARD #3 P3", "0 SEND P2 #1",
        "1 SENT P3 #2", "1 SEND P3 #3",
        "2 SENT P2 #1", "2 SENT P3 #3",
        "END 5",
        "PACKET #1 SENT P1 P2 2 0", "PACKET #2 SENT P1 P3 1 0", "PACKET #3 SENT P1 P3 2 1",
        "PORT P1 1 0 0 0 0 0 0 0", "PORT P2 0 1 150 0 2 0 0 0", "PORT P3 0 2 150 0 2 100 1 1",
        "GROUP 224.0.0.1 P2,P3 1 1",
    ]


def test_multicast_smoke_and_witnesses():
    smoke(["multicast", "ttl", "linkdown", "aging", "mirror", "fragment", "tunnel", "cutthrough"], n_specs=12)
    found = witnessed_changes("multicast")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet to a group", 0) >= 7, found
    empty = sum(n for key, n in found.items() if key.startswith("A packet to a group with no out port"))
    assert empty >= 7, found
