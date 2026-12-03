"""Fragmentation on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_fragment_full_df_and_no_limit():
    # The MTU of P1 is 100 at 0 (the MTU of P4 fails, 3 ports). #1 (250) is split into 100, 100 and 50: the fragments
    # #3 and #4 get the numbers after the packets of the PACKET commands, then FRAGMENT, then the pieces enter in
    # order. #2 (150, df) is dropped TOOBIG with P1 as its out port. At 1 the limit is taken away: #5 (150, df) enters
    # whole.
    spec = spec_of(features={"fragment": {"pieces": "FULL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MTU at=0 port=P1 mtu=100
        MTU at=0 port=P4 mtu=100
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=250 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=150 prio=2 df=1
        MTU at=1 port=P1 mtu=0
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=150 prio=2 df=1
        END at=8
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MTU_SET P1 100", "0 MTU_FAILED P4",
        "0 ARRIVE #1 P2 10.0.0.1 250", "0 ARRIVE #2 P2 10.0.0.2 150",
        "0 FRAGMENT #1 3", "0 FORWARD #1 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 DROP #2 TOOBIG",
        "0 SEND P1 #1",
        "1 SENT P1 #1", "1 MTU_SET P1 0", "1 ARRIVE #5 P2 10.0.0.3 150", "1 FORWARD #5 P1", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #5",
        "5 SENT P1 #5",
        "END 8",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 DROPPED P2 P1 0 0", "PACKET #3 SENT P2 P1 2 1",
        "PACKET #4 SENT P2 P1 3 2", "PACKET #5 SENT P2 P1 5 2",
        "PORT P1 0 4 400 1 5 0 1", "PORT P2 3 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_fragment_even_head_ttl():
    # EVEN: 250 at MTU 100 is 3 pieces of 84, 83 and 83. The buffer is 200: #1 and #2 enter (room 33 left), #3 does
    # not fit and HEAD pushes out the first queued packet, the piece #1, which makes room 117. The ttl of #1 went
    # down to 2; fragments have no ttl.
    spec = spec_of(buffer=200, drop="HEAD", features={"ttl": {"reply": "NONE", "rprio": 1},
                                                      "fragment": {"pieces": "EVEN"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MTU at=0 port=P1 mtu=100
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=250 prio=2 ttl=3
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MTU_SET P1 100", "0 ARRIVE #1 P2 10.0.0.1 250",
        "0 FRAGMENT #1 3", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 DROP #1 PUSHED", "0 FORWARD #3 P1",
        "0 SEND P1 #2",
        "1 SENT P1 #2", "1 SEND P1 #3",
        "2 SENT P1 #3",
        "END 4",
        "PACKET #1 DROPPED P2 P1 0 0 2", "PACKET #2 SENT P2 P1 1 0 -", "PACKET #3 SENT P2 P1 2 1 -",
        "PORT P1 0 2 166 1 2 100 1", "PORT P2 1 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1",
        "TTL 0 0",
    ]


def test_fragment_smoke_and_witnesses():
    smoke(["fragment", "ttl", "linkdown", "aging", "mirror", "multicast", "tunnel", "cutthrough"], n_specs=12)
    found = witnessed_changes("fragment")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet that is split", 0) >= 7, found
