"""Load-dependent time slices on hand-checked workloads: at every check, the load slice max(min, ⌊target / n⌋), with n
the number of READY or RUNNING processes at that moment, replaces or caps the length of the time slice."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_the_load_slice_replaces_the_slice():
    # RR with 5 ticks, which do not count; target 6, min 1. With a, b and c n is 3, so slices of 2 ticks. a exits at
    # 8; then n is 2 and the slices have 3 ticks; when b exits at 17, c is alone (n = 1, 6 ticks) and ends its C8.
    spec = spec_of(policy="RR", slice_=5, features={"dynslice": {"target": 6, "min": 1, "mode": "REPLACE"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C4
        SPAWN at=0 name=b prio=5 prog=C8
        SPAWN at=0 name=c prio=5 prog=C8
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH b 0", "4 EXPIRE b",
        "4 DISPATCH c 0", "6 EXPIRE c", "6 DISPATCH a 0", "8 EXIT a", "8 DISPATCH b 0", "11 EXPIRE b",
        "11 DISPATCH c 0", "14 EXPIRE c", "14 DISPATCH b 0", "17 EXIT b", "17 DISPATCH c 0", "20 EXIT c",
        "END 20", "PROC a EXITED 8 4 4", "PROC b EXITED 17 8 9", "PROC c EXITED 20 8 12", "CPU 0 20 8",
    ]


def test_the_load_slice_is_at_least_min():
    # Target 4 and min 2: with 3 processes ⌊4 / 3⌋ = 1, so the length is 2. With min 1 it is 1, and a expires at 1.
    workload = """
        SPAWN at=0 name=a prio=5 prog=C3
        SPAWN at=0 name=b prio=5 prog=C3
        SPAWN at=0 name=c prio=5 prog=C3
    """
    spec = spec_of(policy="RR", slice_=5, features={"dynslice": {"target": 4, "min": 2, "mode": "REPLACE"}})
    assert run(spec, workload)[:15] == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH b 0", "4 EXPIRE b",
        "4 DISPATCH c 0", "6 EXPIRE c", "6 DISPATCH a 0", "7 EXIT a", "7 DISPATCH b 0", "8 EXIT b", "8 DISPATCH c 0",
        "9 EXIT c",
    ]
    spec = spec_of(policy="RR", slice_=5, features={"dynslice": {"target": 4, "min": 1, "mode": "REPLACE"}})
    assert run(spec, workload)[3:5] == ["0 DISPATCH a 0", "1 EXPIRE a"]


def test_the_load_slice_caps_the_slice():
    # RR with 3 ticks, target 9, a alone: the load slice is 9. As a cap, the length is min(3, 9) = 3; in place of the
    # slice, it is 9.
    workload = "SPAWN at=0 name=a prio=5 prog=C10"
    spec = spec_of(policy="RR", slice_=3, features={"dynslice": {"target": 9, "min": 1, "mode": "CAP"}})
    assert run(spec, workload)[:9] == ["0 ARRIVE a", "0 DISPATCH a 0", "3 EXPIRE a", "3 DISPATCH a 0", "6 EXPIRE a",
                                       "6 DISPATCH a 0", "9 EXPIRE a", "9 DISPATCH a 0", "10 EXIT a"]
    spec = spec_of(policy="RR", slice_=3, features={"dynslice": {"target": 9, "min": 1, "mode": "REPLACE"}})
    assert run(spec, workload)[:5] == ["0 ARRIVE a", "0 DISPATCH a 0", "9 EXPIRE a", "9 DISPATCH a 0", "10 EXIT a"]


def test_the_load_counts_what_the_cpus_before_did():
    # 2 CPUs, RR with 3 ticks, target 9, CAP. At 1, n is 4 (a and b run, c and d are ready): the length is
    # min(3, 2) = 2. At 2, CPU 0 is handled first: a exits. Then b, on CPU 1, is checked with n = 3, so the length is
    # min(3, 3) = 3 and it does not expire after 2 ticks. It expires at 3.
    spec = spec_of(cpus=2, policy="RR", slice_=3, features={"dynslice": {"target": 9, "min": 1, "mode": "CAP"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C2
        SPAWN at=0 name=b prio=5 prog=C9
        SPAWN at=0 name=c prio=5 prog=C9
        SPAWN at=0 name=d prio=5 prog=C9
    """)[:10] == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 ARRIVE d", "0 DISPATCH a 0", "0 DISPATCH b 1", "2 EXIT a",
        "2 DISPATCH c 0", "3 EXPIRE b", "3 DISPATCH d 1",
    ]


def test_the_cap_applies_to_the_grown_slice():
    # RR with 1 tick, slicegrow up to 8, target 5 as a cap, a alone (n = 1, load slice 5): slices of 1, 2 and 4
    # ticks, then min(8, 5) = 5 ticks from 7 to 11, an expiry at 12, and the exit at 14.
    spec = spec_of(policy="RR", slice_=1, features={"slicegrow": {"max": 8, "block": "RESET"},
                                                     "dynslice": {"target": 5, "min": 1, "mode": "CAP"}})
    assert run(spec, "SPAWN at=0 name=a prio=5 prog=C14")[:11] == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 EXPIRE a", "1 DISPATCH a 0", "3 EXPIRE a", "3 DISPATCH a 0", "7 EXPIRE a",
        "7 DISPATCH a 0", "12 EXPIRE a", "12 DISPATCH a 0", "14 EXIT a",
    ]


def test_dynslice_smoke():
    smoke(["dynslice"], n_specs=10, n_workloads=10)
    smoke(["dynslice", "slicegrow", "slices", "mlfq", "lottery", "fork", "mutex", "memory", "maxprocs", "stop",
           "switchcost", "idle"], n_specs=10, n_workloads=10)


def test_dynslice_changes_have_witnesses():
    found = witnessed_changes("dynslice")
    assert found.get("add", 0) >= 6, found
    assert found.get("The load slice is", 0) >= 6, found
    assert found.get("The length of a time slice is", 0) >= 4, found
