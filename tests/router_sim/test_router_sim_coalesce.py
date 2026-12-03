"""Coalescing (coalesce) on hand-derived workloads."""

from staminabench.benchmarks.router_sim.describe import describe_spec
from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_coalesce_train_dst():
    # #1 (100 bytes) leads: of the others in queue order, #2 has another destination, #3 (64) joins, #4 (200) is
    # larger than 150, #5 (128) joins and makes 3 packets. 292 bytes / 100 = 3 ticks: all three are sent at 3.
    # At 3 #2 leads but #4 is too large, so #2 goes alone (1 tick), then #4 (2 ticks, not a lead).
    spec = spec_of(fwd=5, features={"coalesce": {"small": 150, "max": 3, "match": "DST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.2 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.3 dst=10.0.0.1 size=64 prio=2
        PACKET at=0 in=P2 src=1.1.1.4 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.5 dst=10.0.0.1 size=128 prio=2
        END at=8
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.1 64",
        "0 ARRIVE #4 P2 10.0.0.1 200", "0 ARRIVE #5 P2 10.0.0.1 128",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 FORWARD #5 P1",
        "0 SEND P1 #1", "0 SEND P1 #3", "0 SEND P1 #5",
        "3 SENT P1 #1", "3 SENT P1 #3", "3 SENT P1 #5", "3 SEND P1 #2",
        "4 SENT P1 #2", "4 SEND P1 #4",
        "6 SENT P1 #4",
        "END 8",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENT P2 P1 4 3", "PACKET #3 SENT P2 P1 3 0",
        "PACKET #4 SENT P2 P1 6 4", "PACKET #5 SENT P2 P1 3 0",
        "PORT P1 0 5 592 0 6 2", "PORT P2 5 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_coalesce_policy_picks_lead():
    # PRIORITY: #2 (priority 1) leads; under ANY the first other packet in queue order, #1, follows, and max 2 stops
    # the train: 200 bytes, 2 ticks. #3 is sent alone at 2.
    spec = spec_of(fwd=3, policy="PRIORITY", features={"coalesce": {"small": 100, "max": 2, "match": "ANY"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.2 dst=10.0.0.2 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.3 dst=10.0.0.3 size=100 prio=2
        END at=5
    """)
    assert out[7:] == [
        "0 SEND P1 #2", "0 SEND P1 #1",
        "2 SENT P1 #2", "2 SENT P1 #1", "2 SEND P1 #3",
        "3 SENT P1 #3",
        "END 5",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 SENT P2 P1 2 0", "PACKET #3 SENT P2 P1 3 2",
        "PORT P1 0 3 300 0 3 1", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_coalesce_cut_short_by_linkdown():
    # #1 leads #2 (2 ticks). The DOWN at 1 drops the lead #1; #2 goes back to the queue before #3 and KEEP keeps
    # both. After the UP at 2, #2 leads #3. Waits: #2 queued in the tally of 1, #3 in those of 0 and 1.
    spec = spec_of(fwd=3, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                                    "coalesce": {"small": 100, "max": 2, "match": "DST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        DOWN at=1 port=P1
        UP at=2 port=P1
        END at=6
    """)
    assert out[7:] == [
        "0 SEND P1 #1", "0 SEND P1 #2",
        "1 LINK_DOWN P1", "1 DROP #1 DOWN",
        "2 LINK_UP P1", "2 SEND P1 #2", "2 SEND P1 #3",
        "4 SENT P1 #2", "4 SENT P1 #3",
        "END 6",
        "PACKET #1 DROPPED P2 P1 1 0", "PACKET #2 SENT P2 P1 4 1", "PACKET #3 SENT P2 P1 4 2",
        "PORT P1 0 2 200 1 3 1 2", "PORT P2 3 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_coalesce_shaper_and_gap():
    # Credit 250 at the sending step of 0: #1 (100) leads, #2 (128) joins as 100 + 128 <= 250, #3 would make 328.
    # 228 bytes: 3 ticks; the credit goes down by both: 22. At 3 #1 (100 bytes, EXEMPT) leaves P1 IDLE, and #2 (128)
    # puts it in GAP until 4. At 4 the credit is 22 + 4 x 50 = 222: #3 goes alone (1 tick); credit 122, then 172,
    # 222 at the sending steps of 5 and 6.
    spec = spec_of(fwd=3, features={"shaper": {"burst": 250, "fill": 50, "skip": "HOLD"},
                                    "gap": {"gap": 1, "small": "EXEMPT"},
                                    "coalesce": {"small": 150, "max": 3, "match": "DST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=128 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=7
    """)
    assert out[7:] == [
        "0 SEND P1 #1", "0 SEND P1 #2",
        "3 SENT P1 #1", "3 SENT P1 #2",
        "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 7",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENT P2 P1 3 0", "PACKET #3 SENT P2 P1 5 4",
        "PORT P1 0 3 328 0 4 222 0 1 1", "PORT P2 3 0 0 0 0 250 0 0 0", "PORT P3 0 0 0 0 0 250 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_coalesce_noise_and_budget():
    # Noise: the train #1 + #2 ends at 2 on a noisy link: only the lead is lost and queued again, #2 goes back; at 2
    # the same train is sent again and ends at 4, when the link is no longer noisy.
    spec = spec_of(fwd=3, features={"noise": {"retry": "RESEND", "tries": 1, "place": "SAME"},
                                    "coalesce": {"small": 100, "max": 2, "match": "DST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NOISE at=0 port=P1 ticks=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=6
    """)
    assert out[1:] == [
        "0 NOISY P1 3", "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1", "0 SEND P1 #2",
        "2 LOST P1 #1", "2 SEND P1 #1", "2 SEND P1 #2",
        "4 SENT P1 #1", "4 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 4 0", "PACKET #2 SENT P2 P1 4 0",
        "PORT P1 0 2 200 0 4 1 2", "PORT P2 2 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]
    # Budget 250 (WAIT, at SEND): #2 joins as 100 + 100 <= 250, #3 would make 300. Used 200; at 2 #3 does not fit
    # (300 > 250): stalled at 2 to 7; the window of 8 starts at 8, and #3 is sent alone.
    spec = spec_of(fwd=3, features={"coalesce": {"small": 100, "max": 3, "match": "DST"},
                                    "budget": {"budget": 250, "window": 8, "count": "SEND", "over": "WAIT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=10
    """)
    assert out[7:] == [
        "0 SEND P1 #1", "0 SEND P1 #2",
        "2 SENT P1 #1", "2 SENT P1 #2",
        "8 SEND P1 #3",
        "9 SENT P1 #3",
        "END 10",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 SENT P2 P1 2 0", "PACKET #3 SENT P2 P1 9 8",
        "PORT P1 0 3 300 0 3 1 100 6", "PORT P2 3 0 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_coalesce_followers_keep_their_place_after_a_preemption():
    # When a preemption stops a train, the followers go back with the places in queue order that they had, not right
    # behind the lead. Rate 50. Tick 0: FIFO takes #1, and #3 (same destination) follows; 200 bytes, 4 ticks. Tick 1: #4
    # (priority 1) enters and stops the train. #1 keeps its 3 remaining ticks (RESUME) and the queue order is #1, #2,
    # #3, #4, so FIFO begins #1 again, alone, to 4. Tick 4: #2 leads, #3 has another destination, and #4 follows (150
    # bytes, 3 ticks). Tick 7: #3.
    spec = spec_of(fwd=4, rate=50, features={"coalesce": {"small": 150, "max": 2, "match": "DST"},
                                             "preempt": {"lower": "LOWER", "resume": "RESUME"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=50 prio=1
        END at=14
    """)
    assert [line for line in out if " SEND " in line or " PREEMPT " in line] == [
        "0 SEND P1 #1", "0 SEND P1 #3", "1 PREEMPT P1 #1", "1 SEND P1 #1", "4 SEND P1 #2", "4 SEND P1 #4",
        "7 SEND P1 #3",
    ]
    assert ("When it stops a train, the lead is queued again as Preemption says, and right after that the followers "
            "go back to the queue as above, each with the place in queue order that it had, so they need not come "
            "right after the lead.") in describe_spec(spec)


def test_coalesce_smoke_and_witnesses():
    smoke(["coalesce"])
    smoke(["coalesce", "shaper", "preempt", "noise", "linkdown", "gap", "rates", "budget", "warmup", "llq", "drr",
           "mirror", "histogram"], n_specs=10, seed=1)
    found = witnessed_changes("coalesce")
    assert found.get("add", 0) >= 8, found
    assert found.get("Packets", 0) >= 7, found
    assert found.get("The packets of a train may", 0) >= 7, found
    assert found.get("A train", 0) >= 7, found
