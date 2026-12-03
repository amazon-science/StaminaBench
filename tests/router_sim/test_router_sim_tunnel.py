"""Tunnels on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_tunnel_drop():
    # #1 (150) takes 10.0.0.0/8 with a tunnel of 50: 200 <= 500, WRAP, and P1 sends it for 2 ticks. #2 (460) would
    # grow to 510: dropped OVERSIZE with P1 as its out port; the hits grew. At 1 the ROUTE without the key takes the
    # tunnel away, and the failed ROUTE (P4) changes nothing.
    spec = spec_of(features={"tunnel": {"max": 500, "over": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 tunnel=50
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=150 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=460 prio=2
        ROUTE at=1 net=10.0.0.0/8 port=P2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.3 size=460 prio=2
        ROUTE at=1 net=20.0.0.0/8 port=P4 tunnel=30
        END at=8
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 150", "0 ARRIVE #2 P3 10.0.0.2 460",
        "0 WRAP #1 200", "0 FORWARD #1 P1", "0 DROP #2 OVERSIZE", "0 SEND P1 #1",
        "1 ROUTE_SET 10.0.0.0/8 P2", "1 ARRIVE #3 P3 10.0.0.3 460", "1 ROUTE_FAILED 20.0.0.0/8",
        "1 FORWARD #3 P2", "1 SEND P2 #3",
        "2 SENT P1 #1",
        "6 SENT P2 #3",
        "END 8",
        "PACKET #1 SENT P3 P1 2 0 200", "PACKET #2 DROPPED P3 P1 0 0 460", "PACKET #3 SENT P3 P2 6 0 460",
        "PORT P1 0 1 200 1 2", "PORT P2 0 1 460 0 5", "PORT P3 3 0 0 0 0",
        "ROUTE 10.0.0.0/8 P2 3 - 1", "ROUTE 20.0.0.0/8 P2 0 - 0",
    ]


def test_tunnel_raw_then_fragment():
    # #1 (150) is wrapped to 190 and then split at P1 (MTU 100) into 100 and 90. #2 (280) would grow to 320 > 300:
    # RAW, it goes on with 280 and is split into 100, 100 and 80. The fragment of #1 is #3, those of #2 #4 and #5.
    spec = spec_of(features={"fragment": {"pieces": "FULL"}, "tunnel": {"max": 300, "over": "RAW"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 tunnel=40
        MTU at=0 port=P1 mtu=100
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=150 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=280 prio=2
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MTU_SET P1 100",
        "0 ARRIVE #1 P2 10.0.0.1 150", "0 ARRIVE #2 P2 10.0.0.2 280",
        "0 WRAP #1 190", "0 FRAGMENT #1 2", "0 FORWARD #1 P1", "0 FORWARD #3 P1",
        "0 FRAGMENT #2 3", "0 FORWARD #2 P1", "0 FORWARD #4 P1", "0 FORWARD #5 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #4",
        "4 SENT P1 #4", "4 SEND P1 #5",
        "5 SENT P1 #5",
        "END 7",
        "PACKET #1 SENT P2 P1 1 0 100", "PACKET #2 SENT P2 P1 3 2 100", "PACKET #3 SENT P2 P1 2 1 90",
        "PACKET #4 SENT P2 P1 4 3 100", "PACKET #5 SENT P2 P1 5 4 80",
        "PORT P1 0 5 470 0 5 100 2", "PORT P2 2 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 40 1",
    ]


def test_tunnel_smoke_and_witnesses():
    smoke(["tunnel", "ttl", "linkdown", "aging", "mirror", "multicast", "fragment", "cutthrough"], n_specs=12)
    found = witnessed_changes("tunnel")
    assert found.get("add", 0) >= 8, found
    over = sum(n for key, n in found.items() if key.startswith("A packet that a tunnel would make too large"))
    assert over >= 6, found
    assert found.get("A tunnel", 0) >= 7, found
