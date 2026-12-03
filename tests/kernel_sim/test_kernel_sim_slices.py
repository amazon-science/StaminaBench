"""Time slices by priority on hand-checked workloads: the length is max(1, s + k) by the band of the effective
priority at the moment of the check."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_slices_by_band():
    # RR with 3 ticks; k is 2 for 7 to 9, 0 for 4 to 6 and −1 for 1 to 3. a (8) has 5 ticks, b (2) has 2 ticks.
    # a runs 0 to 4 and expires at 5 with 1 tick left; b runs 5 and 6 and expires at 7; a ends at 8; b ends at 10.
    spec = spec_of(policy="RR", slice_=3, features={"slices": {"extra": (2, 0, -1)}})
    assert run(spec, """
        SPAWN at=0 name=a prio=8 prog=C6
        SPAWN at=0 name=b prio=2 prog=C4
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "5 EXPIRE a", "5 DISPATCH b 0", "7 EXPIRE b", "7 DISPATCH a 0",
        "8 EXIT a", "8 DISPATCH b 0", "10 EXIT b",
        "END 10", "PROC a EXITED 8 6 2", "PROC b EXITED 10 4 6", "CPU 0 10 4",
    ]


def test_the_length_follows_the_effective_priority_at_the_check():
    # k is −2 for 7 to 9, 0 for 4 to 6 and 2 for 1 to 3; RR with 3 ticks. b wakes at 2 with a boost of 2 ticks (5 +
    # 3 = 8). a runs ticks 1 to 3 and expires at 4. b runs tick 4; at the check of tick 5 it still has 1 boost tick,
    # so it is 8 and its slice is max(1, 3 − 2) = 1: it expires. a ends at 7. b runs tick 7, its boost ends after
    # it, and at 8 its slice is 3 again, so it goes on and ends at 9.
    spec = spec_of(policy="RR", slice_=3, features={"wakeboost": {"levels": 3, "ticks": 2},
                                                     "slices": {"extra": (-2, 0, 2)}})
    assert run(spec, """
        SPAWN at=0 name=b prio=5 prog=C1,I1,C3
        SPAWN at=0 name=a prio=5 prog=C5
    """) == [
        "0 ARRIVE b", "0 ARRIVE a", "0 DISPATCH b 0", "1 BLOCK b IO", "1 DISPATCH a 0", "2 WAKE b", "4 EXPIRE a",
        "4 DISPATCH b 0", "5 EXPIRE b", "5 DISPATCH a 0", "7 EXIT a", "7 DISPATCH b 0", "9 EXIT b",
        "END 9", "PROC b EXITED 9 4 4", "PROC a EXITED 7 5 2", "CPU 0 9 5",
    ]


def test_slices_smoke():
    smoke(["slices"], n_specs=10, n_workloads=10)
    smoke(["slices", "aging", "wakeboost", "mlfq", "lottery", "fork", "kill"], n_specs=10, n_workloads=10)


def test_slices_changes_have_witnesses():
    found = witnessed_changes("slices")
    assert found.get("add", 0) >= 5, found
    assert sum(n for key, n in found.items() if key != "add") >= 5, found
