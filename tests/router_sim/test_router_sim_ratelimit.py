"""Source limits (ratelimit) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# Source 1.1.1.1 sends #1 at 1, #2 (to .2) and #3 at 2, #4 at 3 and #6 (to .2) at 4; 2.2.2.2 sends #5 at 3.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=3 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=3 in=P1 src=2.2.2.2 dst=9.9.9.1 size=100 prio=2
    PACKET at=4 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    END at=7
"""


def limits(scope, windows):
    return spec_of(fwd=4, features={"ratelimit": {"window": 3, "count": 2, "scope": scope, "windows": windows}})


def test_source_fixed():
    # Windows of 3 ticks: 0 to 2, 3 to 5. In window 0, #1 and #2 pass and #3 is the third of 1.1.1.1: dropped. In
    # window 1 the count starts again: #4, #5 (another source) and #6 pass. One packet per tick is sent.
    out = run(limits("SOURCE", "FIXED"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2",
        "1 ARRIVE #1 P1 9.9.9.1 100", "1 FORWARD #1 P2", "1 SEND P2 #1",
        "2 SENT P2 #1", "2 ARRIVE #2 P1 9.9.9.2 100", "2 ARRIVE #3 P1 9.9.9.1 100", "2 DROP #3 LIMITED",
        "2 FORWARD #2 P2", "2 SEND P2 #2",
        "3 SENT P2 #2", "3 ARRIVE #4 P1 9.9.9.1 100", "3 ARRIVE #5 P1 9.9.9.1 100", "3 FORWARD #4 P2",
        "3 FORWARD #5 P2", "3 SEND P2 #4",
        "4 SENT P2 #4", "4 ARRIVE #6 P1 9.9.9.2 100", "4 FORWARD #6 P2", "4 SEND P2 #5",
        "5 SENT P2 #5", "5 SEND P2 #6",
        "6 SENT P2 #6",
        "END 7",
        "PACKET #1 SENT P1 P2 2 0", "PACKET #2 SENT P1 P2 3 0", "PACKET #3 DROPPED P1 - 2 0",
        "PACKET #4 SENT P1 P2 4 0", "PACKET #5 SENT P1 P2 5 1", "PACKET #6 SENT P1 P2 6 1",
        "PORT P1 6 0 0 0 0", "PORT P2 0 5 500 0 5", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 5",
        "LIMITED 1.1.1.1 1",
    ]


def test_source_sliding():
    # The window of tick t is t-2 to t. #3 at 2 finds #1 (1) and #2 (2): dropped. #4 at 3 finds #1 and #2 in 1 to 3:
    # dropped too. #6 at 4 finds only #2 (2) in 2 to 4 and passes.
    out = run(limits("SOURCE", "SLIDING"), WORKLOAD)
    drops = [line for line in out if " DROP " in line]
    assert drops == ["2 DROP #3 LIMITED", "3 DROP #4 LIMITED"]
    assert out[-1] == "LIMITED 1.1.1.1 2"


def test_flow():
    # FLOW: (1.1.1.1, 9.9.9.1) has #1 at 1, #3 at 2, #4 at 3; (1.1.1.1, 9.9.9.2) has #2 and #6. With fixed windows
    # no flow has three packets in one window, so nothing is dropped and no LIMITED line is written. With sliding
    # windows #4 finds #1 and #3 in 1 to 3: dropped.
    out = run(limits("FLOW", "FIXED"), WORKLOAD)
    assert not [line for line in out if " DROP " in line or line.startswith("LIMITED")]
    out = run(limits("FLOW", "SLIDING"), WORKLOAD)
    assert [line for line in out if " DROP " in line] == ["3 DROP #4 LIMITED"]
    assert out[-1] == "LIMITED 1.1.1.1 9.9.9.1 1"


def test_down_and_ingress_do_not_count():
    # Count 2 per window of 6 ticks. #1 arrives on the DOWN port P3: dropped DOWN, not counted. #4 is dropped by the
    # ingress limit (P1 has #2 and #3 waiting), before this check: not counted. So #5 and #6 of 1.1.1.1 pass, and
    # #7 at 1 is its third: dropped LIMITED. fwd 4 forwards #2, #3, #5, #6 at 0.
    spec = spec_of(fwd=4, features={
        "ingresscap": {"limit": 2, "drop": "TAIL"},
        "ratelimit": {"window": 6, "count": 2, "scope": "SOURCE", "windows": "FIXED"},
        "linkdown": {"queue": "KEEP", "routes": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        DOWN at=0 port=P3
        PACKET at=0 in=P3 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
        PACKET at=0 in=P1 src=2.2.2.2 dst=9.9.9.2 size=100 prio=2
        PACKET at=0 in=P1 src=2.2.2.2 dst=9.9.9.3 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.5 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.6 size=100 prio=2
        PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.7 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 LINK_DOWN P3", "0 ARRIVE #1 P3 9.9.9.1 100", "0 DROP #1 DOWN",
        "0 ARRIVE #2 P1 9.9.9.2 100", "0 ARRIVE #3 P1 9.9.9.3 100", "0 ARRIVE #4 P1 9.9.9.4 100",
        "0 DROP #4 INGRESS", "0 ARRIVE #5 P2 9.9.9.5 100", "0 ARRIVE #6 P2 9.9.9.6 100", "0 FORWARD #2 P2",
        "0 FORWARD #3 P2", "0 FORWARD #5 P2", "0 FORWARD #6 P2", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 ARRIVE #7 P1 9.9.9.7 100", "1 DROP #7 LIMITED", "1 SEND P2 #3",
        "2 SENT P2 #3", "2 SEND P2 #5",
        "3 SENT P2 #5", "3 SEND P2 #6",
        "4 SENT P2 #6",
        "END 5",
        "PACKET #1 DROPPED P3 - 0 0", "PACKET #2 SENT P1 P2 1 0", "PACKET #3 SENT P1 P2 2 1",
        "PACKET #4 DROPPED P1 - 0 0", "PACKET #5 SENT P2 P2 3 2", "PACKET #6 SENT P2 P2 4 3",
        "PACKET #7 DROPPED P1 - 1 0",
        "PORT P1 4 0 0 0 0 1 0", "PORT P2 2 4 400 0 4 0 0", "PORT P3 1 0 0 0 0 0 5",
        "ROUTE 0.0.0.0/0 P2 4",
        "LIMITED 1.1.1.1 1",
    ]


def test_ratelimit_smoke_and_witnesses():
    smoke(["ratelimit", "ingresscap", "ttl", "linkdown"])
    found = witnessed_changes("ratelimit")
    assert found.get("add", 0) >= 7, found
    for key in ("Packets from one source to different destinations", "The source limit",
                "The window of the source limit is"):
        assert found.get(key, 0) >= 6, (key, found)
    assert sum(n for key, n in found.items() if key.startswith("Up to")) >= 6, found
