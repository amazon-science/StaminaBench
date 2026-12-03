"""Growing time slices on hand-checked workloads: the factor doubles at every EXPIRE up to `max`, goes back to 1 or is
halved at every BLOCK, and multiplies the length that the policy and slices give."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO = """
    SPAWN at=0 name=a prio=5 prog=C14
    SPAWN at=0 name=b prio=5 prog=C14
"""


def test_the_factor_doubles_up_to_max():
    # RR with 2 ticks, max 4. a and b take turns: 2 ticks each (factor 1), then 4 each (factor 2), then a has 8
    # ticks (factor 4) and ends its last 8 ticks at 20; b then runs its last 8 and exits at 28.
    spec = spec_of(policy="RR", slice_=2, features={"slicegrow": {"max": 4, "block": "RESET"}})
    assert run(spec, TWO) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH b 0", "4 EXPIRE b", "4 DISPATCH a 0",
        "8 EXPIRE a", "8 DISPATCH b 0", "12 EXPIRE b", "12 DISPATCH a 0", "20 EXIT a", "20 DISPATCH b 0", "28 EXIT b",
        "END 28", "PROC a EXITED 20 14 6", "PROC b EXITED 28 14 14", "CPU 0 28 6",
    ]
    # With max 2, the slices stay at 4 ticks after the first expiry.
    spec = spec_of(policy="RR", slice_=2, features={"slicegrow": {"max": 2, "block": "RESET"}})
    assert run(spec, TWO)[10:18] == ["12 DISPATCH a 0", "16 EXPIRE a", "16 DISPATCH b 0", "20 EXPIRE b",
                                     "20 DISPATCH a 0", "24 EXIT a", "24 DISPATCH b 0", "28 EXIT b"]


def test_a_block_resets_or_halves_the_factor():
    # RR with 1 tick, max 8, a alone. Slices of 1, 2 and 4 ticks: expiries at 1 and 3, then a ends its C7 at 7 and
    # blocks with factor 4. With RESET it comes back with factor 1: expiries at 9 (1 tick) and 11 (2 ticks), exit at
    # 12. With HALVE it comes back with factor 2: an expiry at 10, then factor 4, and the exit at 12.
    workload = "SPAWN at=0 name=a prio=5 prog=C7,I1,C4"
    head = ["0 ARRIVE a", "0 DISPATCH a 0", "1 EXPIRE a", "1 DISPATCH a 0", "3 EXPIRE a", "3 DISPATCH a 0",
            "7 BLOCK a IO", "8 WAKE a", "8 DISPATCH a 0"]
    spec = spec_of(policy="RR", slice_=1, features={"slicegrow": {"max": 8, "block": "RESET"}})
    assert run(spec, workload) == head + [
        "9 EXPIRE a", "9 DISPATCH a 0", "11 EXPIRE a", "11 DISPATCH a 0", "12 EXIT a",
        "END 12", "PROC a EXITED 12 11 0", "CPU 0 11 6",
    ]
    spec = spec_of(policy="RR", slice_=1, features={"slicegrow": {"max": 8, "block": "HALVE"}})
    assert run(spec, workload) == head + [
        "10 EXPIRE a", "10 DISPATCH a 0", "12 EXIT a",
        "END 12", "PROC a EXITED 12 11 0", "CPU 0 11 5",
    ]


def test_the_factor_multiplies_the_slice_of_mlfq_and_of_slices():
    # MLFQ with slices 1, 2 and 3, max 4. a alone: level 0 with factor 1 is 1 tick, level 1 with factor 2 is 4
    # ticks (1 to 4), level 2 with factor 4 is 12 ticks (5 to 16), and again 12 from 17; its C20 ends at 20.
    spec = spec_of(policy="MLFQ", features={"mlfq": {"slices": (1, 2, 3), "boost": 30},
                                            "slicegrow": {"max": 4, "block": "RESET"}})
    assert run(spec, "SPAWN at=0 name=a prio=5 prog=C20") == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 EXPIRE a", "1 DISPATCH a 0", "5 EXPIRE a", "5 DISPATCH a 0",
        "17 EXPIRE a", "17 DISPATCH a 0", "20 EXIT a",
        "END 20", "PROC a EXITED 20 20 0", "CPU 0 20 4",
    ]
    # RR with 2 ticks and slices adding 1 to every band: L is 3, so slices of 3 and 6 ticks, then the exit at 10.
    spec = spec_of(policy="RR", slice_=2, features={"slices": {"extra": (1, 1, 1)},
                                                     "slicegrow": {"max": 8, "block": "RESET"}})
    assert run(spec, "SPAWN at=0 name=a prio=5 prog=C10")[:7] == [
        "0 ARRIVE a", "0 DISPATCH a 0", "3 EXPIRE a", "3 DISPATCH a 0", "9 EXPIRE a", "9 DISPATCH a 0", "10 EXIT a"]


def test_a_preempted_process_keeps_its_factor():
    # PRIORITY with preemption and 2 ticks, max 4. a expires at 2 (factor 2) and is preempted by b (7) at 3. It
    # starts a new time slice at 4, of 2 × 2 = 4 ticks, so it expires at 8 (factor 4), and exits at 10.
    spec = spec_of(policy="PRIORITY", slice_=2, preempt=True, features={"slicegrow": {"max": 4, "block": "RESET"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C9
        SPAWN at=3 name=b prio=7 prog=C1
    """) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH a 0", "3 ARRIVE b", "3 PREEMPT a",
        "3 DISPATCH b 0", "4 EXIT b", "4 DISPATCH a 0", "8 EXPIRE a", "8 DISPATCH a 0", "10 EXIT a",
        "END 10", "PROC a EXITED 10 9 1", "PROC b EXITED 4 1 0", "CPU 0 10 5",
    ]


def test_slicegrow_smoke():
    smoke(["slicegrow"], n_specs=10, n_workloads=10)
    smoke(["slicegrow", "slices", "dynslice", "mlfq", "lottery", "interactive", "stop", "hotplug", "yielding",
           "quota", "fork"], n_specs=10, n_workloads=10)


def test_slicegrow_changes_have_witnesses():
    found = witnessed_changes("slicegrow", n_specs=12)
    assert found.get("add", 0) >= 8, found
    assert found.get("The slice factor of a process", 0) >= 3, found
    assert found.get("When a process blocks, its slice factor", 0) >= 2, found
