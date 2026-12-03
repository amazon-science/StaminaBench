"""Duplicates (dedup) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# Every packet goes from 1.1.1.1 to 9.9.9.9 with 100 bytes, but #3 (200 bytes). #6 arrives on P4, which a router of
# three ports lacks: it is dropped NOPORT and is never an earlier packet.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.9 size=200 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
    PACKET at=4 in=P1 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
    PACKET at=4 in=P4 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
    PACKET at=5 in=P2 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
    END at=8
"""


def dedup(count, ports, **extra):
    return spec_of(features={"dedup": {"window": 3, "count": count, "ports": ports}, **extra})


def drops(out):
    return [line for line in out if " DROP " in line]


def test_any_any():
    # Window 3: an earlier packet of the ticks t-2 to t counts. #2 repeats #1 (0) on another port: duplicate. #3 has
    # another size. #4 at 2 repeats #1 (0). #5 at 4 finds #4 (2), dropped but counted under ANY: duplicate. #7 at 5
    # finds #5 (4): duplicate; #6 does not count.
    out = run(dedup("ANY", "ANY"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.9 100", "0 ARRIVE #2 P3 9.9.9.9 100",
        "0 DROP #2 DUPLICATE", "0 FORWARD #1 P2", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 ARRIVE #3 P1 9.9.9.9 200", "1 FORWARD #3 P2", "1 SEND P2 #3",
        "2 ARRIVE #4 P1 9.9.9.9 100", "2 DROP #4 DUPLICATE",
        "3 SENT P2 #3",
        "4 ARRIVE #5 P1 9.9.9.9 100", "4 DROP #5 DUPLICATE", "4 ARRIVE #6 P4 9.9.9.9 100", "4 DROP #6 NOPORT",
        "5 ARRIVE #7 P2 9.9.9.9 100", "5 DROP #7 DUPLICATE",
        "END 8",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 DROPPED P3 - 0 0", "PACKET #3 SENT P1 P2 3 0",
        "PACKET #4 DROPPED P1 - 2 0", "PACKET #5 DROPPED P1 - 4 0", "PACKET #6 DROPPED P4 - 4 0",
        "PACKET #7 DROPPED P2 - 5 0",
        "PORT P1 4 0 0 0 0 2", "PORT P2 1 2 300 0 3 1", "PORT P3 1 0 0 0 0 1",
        "ROUTE 0.0.0.0/0 P2 2",
    ]


def test_kept():
    # KEPT: #2 finds #1 waiting and #4 finds #1 sent: duplicates. #5 at 4 finds only #4 (2), which is DROPPED: it
    # does not count, so #5 is forwarded. #7 at 5 finds #5 (4), being sent: duplicate.
    assert drops(run(dedup("KEPT", "ANY"), WORKLOAD)) == [
        "0 DROP #2 DUPLICATE", "2 DROP #4 DUPLICATE", "4 DROP #6 NOPORT", "5 DROP #7 DUPLICATE"]


def test_same_port():
    # SAME: #2 arrives on P3, #1 on P1: no duplicate. #4 repeats #1 on P1; #5 finds #4 on P1 (counted under ANY);
    # #7 arrives on P2, where no earlier packet arrived.
    assert drops(run(dedup("ANY", "SAME"), WORKLOAD)) == [
        "2 DROP #4 DUPLICATE", "4 DROP #5 DUPLICATE", "4 DROP #6 NOPORT"]


def test_a_packet_dropped_on_a_down_port_is_an_earlier_packet():
    # #1 arrives on the DOWN port P3 and is dropped DOWN before the check, but it arrived: under ANY #2 repeats it.
    # Under KEPT #1 is DROPPED and does not count.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        DOWN at=0 port=P3
        PACKET at=0 in=P3 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
        PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.9 size=100 prio=2
        END at=3
    """
    down = {"linkdown": {"queue": "KEEP", "routes": "KEEP"}}
    assert drops(run(dedup("ANY", "ANY", **down), workload)) == ["0 DROP #1 DOWN", "1 DROP #2 DUPLICATE"]
    assert drops(run(dedup("KEPT", "ANY", **down), workload)) == ["0 DROP #1 DOWN"]


def test_dedup_smoke_and_witnesses():
    smoke(["dedup", "shun", "linkdown", "ingresscap", "ratelimit", "remark", "vlan", "mirror", "fragment", "nat"],
          n_specs=8, n_workloads=8)
    found = witnessed_changes("dedup")
    assert found.get("add", 0) >= 7, found
    assert found.get("Duplicates are", 0) >= 6, found
    assert found.get("Only an earlier packet that is not dropped", 0) + found.get("An earlier packet", 0) >= 12, found
    assert found.get("Only an earlier packet that arrived on the same port", 0) >= 3, found
