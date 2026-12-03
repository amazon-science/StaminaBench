"""The LOTTERY policy on hand-checked workloads: the generator, the tickets by band, and one draw per dispatch."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_draws_with_two_cpus():
    # Seed 7, tickets 5 (7 to 9), 3 (4 to 6), 1 (1 to 3). The numbers r are 7, 1282168116, 642666333, 712265938,
    # with ⌊r / 65536⌋ = 0, 19564, 9806, 10868.
    # Tick 0: T = 5 + 3 + 1 + 3 = 12, d = 0, the sum exceeds 0 at a. Then T = 7 (b, c, d), d = 19564 mod 7 = 6: the
    # sums are 3 (b), 4 (c), 7 (d), so d wins. Tick 2: T = 4 (b, c), d = 9806 mod 4 = 2, b wins (3 > 2); then c.
    spec = spec_of(cpus=2, policy="LOTTERY", slice_=4, features={"lottery": {"seed": 7, "tickets": (5, 3, 1)}})
    assert run(spec, """
        SPAWN at=0 name=a prio=8 prog=C2
        SPAWN at=0 name=b prio=5 prog=C2
        SPAWN at=0 name=c prio=2 prog=C2
        SPAWN at=0 name=d prio=5 prog=C2
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 ARRIVE d", "0 DISPATCH a 0", "0 DISPATCH d 1",
        "2 EXIT a", "2 EXIT d", "2 DISPATCH b 0", "2 DISPATCH c 1", "4 EXIT b", "4 EXIT c",
        "END 4", "PROC a EXITED 2 2 0", "PROC b EXITED 4 2 2", "PROC c EXITED 4 2 2", "PROC d EXITED 2 2 0",
        "CPU 0 4 2", "CPU 1 4 2",
    ]


def test_draw_after_expiry_and_the_urgency_direction():
    # Smaller is more urgent, so a (2) has 5 tickets and b (8) has 1. Seed 7: at 0, d = 0, a wins. a expires at 2:
    # the queue is b, a, T = 6, d = 19564 mod 6 = 4; the sums are 1 (b) and 6 (a), so a wins again. a ends at 3,
    # and b runs alone.
    spec = spec_of(policy="LOTTERY", slice_=2, urgent="LOW", features={"lottery": {"seed": 7, "tickets": (5, 3, 1)}})
    assert run(spec, """
        SPAWN at=0 name=a prio=2 prog=C3
        SPAWN at=0 name=b prio=8 prog=C3
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH a 0", "3 EXIT a", "3 DISPATCH b 0",
        "5 EXPIRE b", "5 DISPATCH b 0", "6 EXIT b",
        "END 6", "PROC a EXITED 3 3 0", "PROC b EXITED 6 3 3", "CPU 0 6 4",
    ]


def test_lottery_smoke():
    smoke(["lottery"], n_specs=10, n_workloads=10)
    smoke(["lottery", "aging", "slices", "edf", "mutex", "fork", "kill"], n_specs=10, n_workloads=10)


def test_lottery_changes_have_witnesses():
    found = witnessed_changes("lottery")
    assert found.get("add", 0) >= 8 and found.get("The seed of the lottery is", 0) >= 6, found
    assert sum(n for key, n in found.items() if key.startswith("A process whose")) >= 5, found
