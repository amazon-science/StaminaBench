"""Port mirroring on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_mirror_send_low():
    # SEND: P1 begins to send #1 in the sending step of tick 0, and the copy #3 (priority 3) asks to enter the queue
    # of P2 right after the SEND event. The sending step reaches P2 after P1, so P2 begins to send the copy in the
    # same step. The MIRROR for P4 fails (3 ports). At 2 the mirror of P1 stops, so #2 is not copied.
    spec = spec_of(features={"mirror": {"when": "SEND", "prio": "LOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MIRROR at=0 from=P1 to=P2
        MIRROR at=0 from=P4 to=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        MIRROR at=2 from=P1 to=P1
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MIRROR_SET P1 P2", "0 MIRROR_FAILED P4 P1",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.2 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 SEND P1 #1", "0 COPY #3 #1", "0 FORWARD #3 P2", "0 SEND P2 #3",
        "2 SENT P1 #1", "2 SENT P2 #3", "2 MIRROR_OFF P1", "2 SEND P1 #2",
        "3 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P1 3 2", "PACKET #3 SENT P3 P2 2 0",
        "PORT P1 0 2 300 0 3 1", "PORT P2 0 1 200 0 2 0", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_mirror_sent_same_priority():
    # SENT and SAME: copies are made in the transmission step, right after the SENT event, with the priority of the
    # packet; P1 and P2 mirror each other, but copies are never copied. At 1, the copy #4 of #1 (priority 1) enters
    # the queue of P2, which is sending #2; at 2 PRIORITY makes P2 send #4 before #3 (priority 3). The copy #5 of #2
    # is made at 2 and P1 sends it in the sending step of that tick; #6, the copy of #3, at 4.
    spec = spec_of(fwd=3, policy="PRIORITY", features={"mirror": {"when": "SENT", "prio": "SAME"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        MIRROR at=0 from=P1 to=P2
        MIRROR at=0 from=P2 to=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=1
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.2 size=100 prio=3
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 MIRROR_SET P1 P2", "0 MIRROR_SET P2 P1",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 20.0.0.1 200", "0 ARRIVE #3 P3 20.0.0.2 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 FORWARD #3 P2", "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P1 #1", "1 COPY #4 #1", "1 FORWARD #4 P2",
        "2 SENT P2 #2", "2 COPY #5 #2", "2 FORWARD #5 P1", "2 SEND P1 #5", "2 SEND P2 #4",
        "3 SENT P2 #4", "3 SEND P2 #3",
        "4 SENT P1 #5", "4 SENT P2 #3", "4 COPY #6 #3", "4 FORWARD #6 P1", "4 SEND P1 #6",
        "5 SENT P1 #6",
        "END 7",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P2 2 0", "PACKET #3 SENT P3 P2 4 3",
        "PACKET #4 SENT P3 P2 3 1", "PACKET #5 SENT P3 P1 4 0", "PACKET #6 SENT P3 P1 5 0",
        "PORT P1 0 3 400 0 4 1", "PORT P2 0 3 400 0 4 2", "PORT P3 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 P2 2",
    ]


def test_mirror_arrive_down_and_full():
    # ARRIVE: packets that arrive on P3 are copied right after their ARRIVE event, in the commands step. The mirror
    # port P2 is DOWN (KEEP): the copy #2 enters its queue and waits there; the copy #4 does not fit (room 300 - 200)
    # and is dropped FULL, with P2 as its out port. fwd 1: #3 waits until 1. At 1 P3 goes down, so #5 is dropped
    # right after its ARRIVE event and is not copied. P2 comes back at 2 and sends #2.
    spec = spec_of(buffer=300, fwd=1, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                                                "mirror": {"when": "ARRIVE", "prio": "LOW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MIRROR at=0 from=P3 to=P2
        DOWN at=0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=150 prio=1
        DOWN at=1 port=P3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
        UP at=2 port=P2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MIRROR_SET P3 P2", "0 LINK_DOWN P2",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 COPY #2 #1", "0 FORWARD #2 P2",
        "0 ARRIVE #3 P3 10.0.0.2 150", "0 COPY #4 #3", "0 DROP #4 FULL",
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 LINK_DOWN P3", "1 ARRIVE #5 P3 10.0.0.3 100", "1 DROP #5 DOWN", "1 FORWARD #3 P1",
        "2 SENT P1 #1", "2 LINK_UP P2", "2 SEND P1 #3", "2 SEND P2 #2",
        "4 SENT P1 #3", "4 SENT P2 #2",
        "END 6",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P2 4 2", "PACKET #3 SENT P3 P1 4 2",
        "PACKET #4 DROPPED P3 P2 0 0", "PACKET #5 DROPPED P3 - 1 0",
        "PORT P1 0 2 350 0 4 0 0", "PORT P2 0 1 200 1 2 2 0", "PORT P3 3 0 0 0 0 5 2",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_mirror_replica_head():
    # #2 goes to the members P1 and P2 of its group, its replica #3 to P2. P2 mirrors to P3: a replica is not a copy,
    # so when P2 begins to send #3 it is copied (#4, priority 3). The queue of P3 holds #1 (200 of 250 bytes): HEAD
    # pushes #1 out to make room for the copy, and P3, which the sending step reaches after P2, sends the copy.
    spec = spec_of(buffer=250, drop="HEAD", features={"mirror": {"when": "SEND", "prio": "LOW"},
                                                      "multicast": {"inport": "SKIP", "empty": "DROP"}})
    out = run(spec, """
        JOIN at=0 group=224.0.0.1 port=P1
        JOIN at=0 group=224.0.0.1 port=P2
        MIRROR at=0 from=P2 to=P3
        ROUTE at=0 net=10.0.0.0/8 port=P3
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=224.0.0.1 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 JOINED 224.0.0.1 P1", "0 JOINED 224.0.0.1 P2", "0 MIRROR_SET P2 P3", "0 ROUTE_SET 10.0.0.0/8 P3",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 224.0.0.1 100",
        "0 FORWARD #1 P3", "0 REPLICA #3 #2", "0 FORWARD #2 P1", "0 FORWARD #3 P2",
        "0 SEND P1 #2", "0 SEND P2 #3", "0 COPY #4 #3", "0 DROP #1 PUSHED", "0 FORWARD #4 P3", "0 SEND P3 #4",
        "1 SENT P1 #2", "1 SENT P2 #3", "1 SENT P3 #4",
        "END 3",
        "PACKET #1 DROPPED P3 P3 0 0", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 SENT P3 P2 1 0",
        "PACKET #4 SENT P3 P3 1 0",
        "PORT P1 0 1 100 0 1 0", "PORT P2 0 1 100 0 1 1", "PORT P3 2 1 100 1 1 0",
        "ROUTE 10.0.0.0/8 P3 1",
        "GROUP 224.0.0.1 P1,P2 1 1",
    ]


def test_mirror_smoke_and_witnesses():
    smoke(["mirror", "ttl", "linkdown", "aging", "multicast", "fragment", "tunnel", "cutthrough"], n_specs=12)
    found = witnessed_changes("mirror")
    assert found.get("add", 0) >= 8, found
    assert found.get("Mirror ports", 0) >= 7, found
    assert found.get("Copies", 0) >= 3, found
