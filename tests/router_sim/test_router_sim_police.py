"""Policing on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_police_drop():
    # burst 300, fill 100. Tick 0: every bucket holds 300 (the fill stops at 300). #1 takes 200 of P2's bucket (100
    # left); #2 (200) exceeds it and is dropped POLICED, with no route hit; fwd 2 leaves #3 waiting. Tick 1: P2 gains
    # 100 (200); #3 (300) takes all of P3's 300. P3 refills by 100 per forwarding step: 100, 200, 300 at ticks 2, 3,
    # 4, and P2 reaches 300 at tick 2.
    spec = spec_of(features={"police": {"burst": 300, "fill": 100, "exceed": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=300 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 200",
        "0 ARRIVE #3 P3 10.0.0.3 300", "0 FORWARD #1 P1", "0 DROP #2 POLICED", "0 SEND P1 #1",
        "1 FORWARD #3 P1",
        "2 SENT P1 #1", "2 SEND P1 #3",
        "END 5",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 DROPPED P2 - 0 0", "PACKET #3 SENDING P3 P1 - 2",
        "PORT P1 0 1 200 0 5 300", "PORT P2 2 0 0 0 0 300", "PORT P3 1 0 0 0 0 300",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_police_demote():
    # burst 300, fill 50, DEMOTE, fwd 3, PRIORITY. #1 takes all 300 tokens of P2. #2 (priority 1) exceeds: it is
    # demoted to priority 3 and goes on without tokens. #3 exceeds with priority 3: dropped POLICED. #4 waits for tick
    # 1 and takes 100 of P1's bucket. PRIORITY then sees #1 and #2 both with priority 3, so P1 sends #1 first (queue
    # order), and at tick 3 it sends #4 (priority 2) before #2. P2's bucket ends at 0 + 5 × 50 = 250.
    spec = spec_of(ports=2, fwd=3, policy="PRIORITY",
                   features={"police": {"burst": 300, "fill": 50, "exceed": "DEMOTE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=3
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 ARRIVE #2 P2 10.0.0.2 100",
        "0 ARRIVE #3 P2 10.0.0.3 100", "0 ARRIVE #4 P1 10.0.0.4 100",
        "0 FORWARD #1 P1", "0 DEMOTED #2", "0 FORWARD #2 P1", "0 DROP #3 POLICED", "0 SEND P1 #1",
        "1 FORWARD #4 P1",
        "3 SENT P1 #1", "3 SEND P1 #4",
        "4 SENT P1 #4", "4 SEND P1 #2",
        "5 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENT P2 P1 5 4", "PACKET #3 DROPPED P2 - 0 0",
        "PACKET #4 SENT P1 P1 4 3",
        "PORT P1 1 3 500 0 5 300", "PORT P2 3 0 0 0 0 250",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_police_smoke_and_witnesses():
    smoke(["police"])
    smoke(["police", "acl", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("police")
    assert found.get("add", 0) >= 8, found
    exceed = found.get("A packet that exceeds the bucket of its in port is", 0) + found.get(
        "A packet of priority 1 or 2 that exceeds the bucket of its in port is", 0)
    assert exceed >= 7, found
    assert found.get("The bucket of a port", 0) >= 12, found  # burst and fill
