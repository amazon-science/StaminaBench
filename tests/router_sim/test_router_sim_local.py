"""Local delivery on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

LOCAL_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    ADDR at=0 addr=10.0.0.1
    PACKET at=0 in=P3 src=20.0.0.7 dst=10.0.0.1 size=150 prio=2
    PACKET at=0 in=P3 src=20.0.0.8 dst=10.0.0.2 size=100 prio=2
    ADDR at=1 addr=10.0.0.1
    ADDR at=1 addr=20.0.0.9
    PACKET at=1 in=P2 src=10.0.0.1 dst=20.0.0.9 size=100 prio=3
    END at=4
"""


def test_local_echo():
    # #1 goes to the router address 10.0.0.1: delivered, and answered with the echo #3 (from 10.0.0.1 to 20.0.0.7,
    # 150 bytes, in port P3), which waits for tick 1. At tick 1 the second ADDR for 10.0.0.1 fails; the echo takes
    # route 20.0.0.0/8, and #4 (to the new address 20.0.0.9) is delivered and echoed by #5 (to 10.0.0.1, in port P2).
    # At tick 2 #5 is delivered, but the router created it, so it gets no echo.
    out = run(spec_of(features={"local": {"echo": "ECHO"}}), LOCAL_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ADDR_SET 10.0.0.1",
        "0 ARRIVE #1 P3 10.0.0.1 150", "0 ARRIVE #2 P3 10.0.0.2 100",
        "0 DELIVER #1", "0 ECHO #3 #1", "0 FORWARD #2 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 ADDR_FAILED 10.0.0.1", "1 ADDR_SET 20.0.0.9", "1 ARRIVE #4 P2 20.0.0.9 100",
        "1 FORWARD #3 P2", "1 DELIVER #4", "1 ECHO #5 #4", "1 SEND P2 #3",
        "2 DELIVER #5",
        "3 SENT P2 #3",
        "END 4",
        "PACKET #1 DELIVERED P3 - 0 0", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 SENT P3 P2 3 1",
        "PACKET #4 DELIVERED P2 - 1 0", "PACKET #5 DELIVERED P2 - 2 1",
        "PORT P1 0 1 100 0 1", "PORT P2 1 1 150 0 2", "PORT P3 2 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 P2 1",
        "LOCAL 3 2",
    ]


def test_local_no_echo():
    # NONE: the same deliveries without echoes, so the packet of tick 1 is #3; P2 sends nothing.
    out = run(spec_of(features={"local": {"echo": "NONE"}}), LOCAL_WORKLOAD)
    assert out[5:8] == ["0 DELIVER #1", "0 FORWARD #2 P1", "0 SEND P1 #2"]
    assert "1 DELIVER #3" in out and not any(" ECHO " in line for line in out)
    assert out[-1] == "LOCAL 2 0"


def test_local_after_ttl():
    # fwd 3, replies of priority 3. #1 (ttl 1, to the router address) is dropped TTL before it can be delivered;
    # its reply #4 goes from 5.5.5.5 to 7.7.7.7. #2 (ttl 1) is dropped too; its reply #5 goes to the router address
    # 5.5.5.5. #3 (ttl 2) has ttl 1 left and is delivered, with the echo #6. At tick 1 the reply #5 is delivered but
    # gets no echo (the router created it); #4 and #6 take the default route.
    spec = spec_of(fwd=3, features={"ttl": {"reply": "SEND", "rprio": 3}, "local": {"echo": "ECHO"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        ADDR at=0 addr=5.5.5.5
        PACKET at=0 in=P2 src=7.7.7.7 dst=5.5.5.5 size=100 prio=2 ttl=1
        PACKET at=0 in=P2 src=5.5.5.5 dst=8.8.8.8 size=100 prio=2 ttl=1
        PACKET at=0 in=P3 src=7.7.7.7 dst=5.5.5.5 size=200 prio=2 ttl=2
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ADDR_SET 5.5.5.5",
        "0 ARRIVE #1 P2 5.5.5.5 100", "0 ARRIVE #2 P2 8.8.8.8 100", "0 ARRIVE #3 P3 5.5.5.5 200",
        "0 DROP #1 TTL", "0 REPLY #4 #1", "0 DROP #2 TTL", "0 REPLY #5 #2", "0 DELIVER #3", "0 ECHO #6 #3",
        "1 FORWARD #4 P1", "1 DELIVER #5", "1 FORWARD #6 P1", "1 SEND P1 #4",
        "2 SENT P1 #4", "2 SEND P1 #6",
        "END 4",
        "PACKET #1 DROPPED P2 - 0 0 0", "PACKET #2 DROPPED P2 - 0 0 0", "PACKET #3 DELIVERED P3 - 0 0 1",
        "PACKET #4 SENT P2 P1 2 1 -", "PACKET #5 DELIVERED P2 - 1 1 -", "PACKET #6 SENDING P3 P1 - 2 -",
        "PORT P1 0 1 64 0 3", "PORT P2 2 0 0 0 0", "PORT P3 1 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 2",
        "TTL 2 2",
        "LOCAL 2 1",
    ]


def test_local_smoke_and_witnesses():
    smoke(["local"])
    smoke(["local", "acl", "police", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("local")
    assert found.get("add", 0) >= 8, found
    assert found.get("The router", 0) >= 7, found  # echo
