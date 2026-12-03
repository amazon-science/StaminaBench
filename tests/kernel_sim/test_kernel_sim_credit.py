"""Credits and the CREDIT policy on hand-checked workloads: grants by band at creation and at refills, up to the cap,
1 credit per tick run, the processes with more than 0 credits first, the head of the ready queue for a process that
wakes with credits, and the order of the refill among the other actions at the start of a tick."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec


def credit(period=4, grants=(3, 2, 1), cap=4, wake_head=False, policy="CREDIT", features=None, **core):
    return spec_of(policy=policy, features={"credit": {"period": period, "grants": grants, "cap": cap,
                                                       "wake_head": wake_head}, **(features or {})}, **core)


def test_credit_order_refill_and_cost():
    # Slice 2, a larger number more urgent. a (8) starts with 3 credits and b (2) with 1. a runs 0 and 1 (1 left)
    # and expires; b runs 2 and 3 (−1). The refill at 4 comes before the completion step: a gets min(4, 1 + 3) = 4,
    # b gets min(4, −1 + 1) = 0. b expires at 4, and a (4) runs 4 and 5 (2) and expires at 6. Round robin would
    # take b now, but b has 0 credits, so a goes first again, runs 6 (1) and exits at 7. b runs 7 (−1), gets the
    # refill of 8 (0) and exits at 8.
    assert run(credit(slice_=2), """
        SPAWN at=0 name=a prio=8 prog=C5
        SPAWN at=0 name=b prio=2 prog=C3
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH b 0", "4 EXPIRE b", "4 DISPATCH a 0",
        "6 EXPIRE a", "6 DISPATCH a 0", "7 EXIT a", "7 DISPATCH b 0", "8 EXIT b",
        "END 8", "PROC a EXITED 7 5 2 1", "PROC b EXITED 8 3 5 0", "CPU 0 8 5",
    ]


WAKE = """
    SPAWN at=0 name=a prio=5 prog=C1,I1,C2
    SPAWN at=0 name=b prio=5 prog=C4
    SPAWN at=0 name=c prio=5 prog=C2
"""


def test_a_process_that_wakes_with_credits_goes_to_the_head():
    # Slice 3, every process starts with 2 credits, no refill before the end. a runs 0 (1 credit), blocks at 1 until
    # 2, and wakes with 1 credit, so it enters the ready queue at its head, before c. b expires at 4 with −1 credit.
    # a runs 4 and 5 (−1), then c (2) runs 6 and 7 (0), then b (−1) runs 8 (−2).
    assert run(credit(period=10, cap=5, wake_head=True, slice_=3), WAKE) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "1 BLOCK a IO", "1 DISPATCH b 0", "2 WAKE a",
        "4 EXPIRE b", "4 DISPATCH a 0", "6 EXIT a", "6 DISPATCH c 0", "8 EXIT c", "8 DISPATCH b 0", "9 EXIT b",
        "END 9", "PROC a EXITED 6 3 2 -1", "PROC b EXITED 9 4 5 -2", "PROC c EXITED 8 2 6 0", "CPU 0 9 5",
    ]
    # Without the rule, a enters the tail, behind c, and c runs first.
    assert run(credit(period=10, cap=5, wake_head=False, slice_=3), WAKE) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "1 BLOCK a IO", "1 DISPATCH b 0", "2 WAKE a",
        "4 EXPIRE b", "4 DISPATCH c 0", "6 EXIT c", "6 DISPATCH a 0", "8 EXIT a", "8 DISPATCH b 0", "9 EXIT b",
        "END 9", "PROC a EXITED 8 3 4 -1", "PROC b EXITED 9 4 5 -2", "PROC c EXITED 6 2 4 0", "CPU 0 9 5",
    ]


def test_credits_under_another_policy_and_the_cap():
    # Round robin, a smaller number more urgent: a (2) gets grants of 4 and b (8) of 1. a runs 0 (3) and blocks
    # until 7; while blocked it gets the refills of 3 (min(5, 7) = 5) and 6 (5). b runs 1 and 2 (−1), and the refill
    # at 3 comes before the completion step in which it exits: b ends with 0. a runs 7 (4) and exits at 8.
    assert run(credit(period=3, grants=(4, 2, 1), cap=5, policy="RR", urgent="LOW"), """
        SPAWN at=0 name=a prio=2 prog=C1,I6,C1
        SPAWN at=0 name=b prio=8 prog=C2
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "1 BLOCK a IO", "1 DISPATCH b 0", "3 EXIT b", "7 WAKE a",
        "7 DISPATCH a 0", "8 EXIT a",
        "END 8", "PROC a EXITED 8 2 0 4", "PROC b EXITED 3 2 1 0", "CPU 0 4 3",
    ]


def test_the_refill_at_the_last_tick_counts():
    # a has 1 credit, runs 0 (0), and stays stopped until the horizon. It gets a refill of 1 at every multiple of 4
    # from 4 to 400, the start of the last tick included: 100 credits.
    spec = credit(grants=(1, 1, 1), cap=200, features={"stop": {"cont_queue": "TAIL", "slice": "KEEP"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C3
        STOP at=1 name=a
    """) == ["0 ARRIVE a", "0 DISPATCH a 0", "1 STOPPED a", "END 400", "PROC a STOPPED - 1 0 100", "CPU 0 1 1"]


def test_refill_after_the_cpu_limit_and_before_deadlocks():
    # The CPU time limit of 3 kills a at the start of tick 4, before the refill of 4, so a keeps 2 − 3 = −1.
    spec = credit(features={"cpulimit": {"limit": 3, "check": "BEFORE"}})
    assert run(spec, "SPAWN at=1 name=a prio=5 prog=C5") == [
        "1 ARRIVE a", "1 DISPATCH a 0", "4 LIMIT a", "4 KILLED a", "END 4", "PROC a KILLED 4 3 0 -1", "CPU 0 3 1",
    ]
    # x and y deadlock at 2 with 0 credits each. At 4 they get the refill (2) before the deadlock is broken: y, the
    # newest, is killed with 2 credits; x takes mutex 2, wakes, runs 4 (1) and exits at 5.
    spec = credit(cap=9, slice_=5, cpus=2, features={"mutex": {"handoff": "FIFO"},
                                                     "deadlock": {"period": 4, "victim": "NEWEST"}})
    assert run(spec, """
        SPAWN at=0 name=x prio=5 prog=C1,L1,C1,L2,C1
        SPAWN at=0 name=y prio=5 prog=C1,L2,C1,L1,C1
    """) == [
        "0 ARRIVE x", "0 ARRIVE y", "0 DISPATCH x 0", "0 DISPATCH y 1", "1 LOCK x 1", "1 LOCK y 2",
        "2 BLOCK x MUTEX", "2 BLOCK y MUTEX", "4 DEADLOCK y", "4 KILLED y", "4 UNLOCK y 2", "4 LOCK x 2", "4 WAKE x",
        "4 DISPATCH x 0", "5 EXIT x", "5 UNLOCK x 1", "5 UNLOCK x 2",
        "END 5", "PROC x EXITED 5 3 0 1", "PROC y KILLED 4 2 0 2", "CPU 0 3 2", "CPU 1 2 1",
        "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ]


def test_refill_before_the_kills_for_out_of_memory():
    # Slice 5. Memory of 12 units: a takes 8 and b (5) waits from 0. a runs 0 to 3 (2 − 4 = −2). At 4, the refill
    # comes first: a gets min(9, −2 + 2) = 0 and b, waiting for memory, min(9, 2 + 2) = 4. Then b has waited 4 ticks,
    # so a is killed with 0 credits; b gets its block, runs 4 (3) and exits at 5.
    spec = credit(cap=9, slice_=5, features={"memory": {"size": 12, "fit": "FIRST", "order": "STRICT"},
                                            "oom": {"limit": 4, "victim": "LARGEST"}})
    text = describe_spec(spec)
    assert "This comes before the kills for out of memory." in text
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C9 mem=8
        SPAWN at=0 name=b prio=5 prog=C1 mem=5
    """) == [
        "0 ARRIVE a", "0 ALLOC a 0", "0 ARRIVE b", "0 MEM_WAIT b", "0 DISPATCH a 0", "4 OOM a", "4 KILLED a",
        "4 ALLOC b 0", "4 DISPATCH b 0", "5 EXIT b",
        "END 5", "PROC a KILLED 4 4 0 0 0", "PROC b EXITED 5 1 0 3 0", "CPU 0 5 2",
    ]


def test_texts():
    text = describe_spec(credit(wake_head=True))
    assert "The scheduling policy is `CREDIT`" in text and "`EXPIRE`" in text
    assert "a process that wakes with more than 0 credits (see Credits), which goes to its head" in text
    assert "<credits>" in text
    text = describe_spec(credit(wake_head=True, policy="RR"))
    assert "wakes with more than 0 credits" not in text and "<credits>" in text


def test_credit_smoke():
    smoke(["credit"], n_specs=8, n_workloads=10)
    smoke(["credit", "aging", "wakeboost", "inherit", "slices", "edf", "stop", "quota", "memory", "maxprocs",
           "cpulimit", "deadlock", "fork", "kill"], n_specs=8, n_workloads=10)


def test_credit_changes_have_witnesses():
    found = witnessed_changes("credit")
    assert found.get("add", 0) >= 8, found
    assert found.get("Credits are", 0) >= 7, found
    assert found.get("A refill", 0) >= 5, found
    assert sum(n for key, n in found.items() if "grant" in key or key.startswith("A process whose")) >= 6, found
    assert found.get("Under the `CREDIT` policy, a process that wakes with more than 0 credits", 0) >= 5, found
