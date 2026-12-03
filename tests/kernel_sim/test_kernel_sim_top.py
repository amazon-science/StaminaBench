"""Top processes (command TOP) on hand-checked workloads. Every expected output was derived from the texts of the
specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C2
    SPAWN at=0 name=bbb prio=5 prog=C6
    SPAWN at=3 name=ccc prio=5 prog=C3
    TOP at=4 n=2
    TOP at=7 n=5
    TOP at=13 n=1
"""
# RR, slice 2, one CPU. aaa runs ticks 0 and 1 and exits at 2. bbb runs 2 and 3, expires at 4; ccc runs 4 and 5,
# expires at 6; bbb runs 6 and 7, expires at 8; ccc runs 8 and exits at 9; bbb runs 9 and 10 and exits at 11.
# t4: aaa (terminated) cpu 2, age 2 − 0 = 2, share 100; bbb cpu 2, age 4, share 50; ccc cpu 0, age 1, share 0.
# t7: bbb cpu 3, age 7, share ⌊300 / 7⌋ = 42; ccc cpu 2, age 4, share 50.
# t13: nothing is left; bbb has cpu 6 and age 11 − 0, share ⌊600 / 11⌋ = 54.
EXPECTED = {
    ("LIVE", "CPU"): [["4 TOP bbb 2 50", "4 TOP ccc 0 0"], ["7 TOP bbb 3 42", "7 TOP ccc 2 50"], ["13 TOP -"]],
    ("LIVE", "SHARE"): [["4 TOP bbb 2 50", "4 TOP ccc 0 0"], ["7 TOP ccc 2 50", "7 TOP bbb 3 42"], ["13 TOP -"]],
    # Equal CPU time: creation order (aaa before bbb at 4, aaa before ccc at 7).
    ("ALL", "CPU"): [["4 TOP aaa 2 100", "4 TOP bbb 2 50"], ["7 TOP bbb 3 42", "7 TOP aaa 2 100", "7 TOP ccc 2 50"],
                     ["13 TOP bbb 6 54"]],
    ("ALL", "SHARE"): [["4 TOP aaa 2 100", "4 TOP bbb 2 50"],
                       ["7 TOP aaa 2 100", "7 TOP ccc 2 50", "7 TOP bbb 3 42"], ["13 TOP aaa 2 100"]],
}


@pytest.mark.parametrize("scope,order", list(EXPECTED))
def test_scopes_and_orders(scope, order):
    at4, at7, at13 = EXPECTED[scope, order]
    spec = spec_of(cpus=1, policy="RR", slice_=2, features={"top": {"scope": scope, "order": order}})
    # The TOP of t4 comes after the expiry of bbb in the completion step, before the dispatch of ccc.
    assert run(spec, WORKLOAD) == (
        ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "2 EXIT aaa", "2 DISPATCH bbb 0", "3 ARRIVE ccc",
         "4 EXPIRE bbb"] + at4 + ["4 DISPATCH ccc 0", "6 EXPIRE ccc", "6 DISPATCH bbb 0"] + at7
        + ["8 EXPIRE bbb", "8 DISPATCH ccc 0", "9 EXIT ccc", "9 DISPATCH bbb 0", "11 EXIT bbb"] + at13
        + ["END 14", "PROC aaa EXITED 2 2 0", "PROC bbb EXITED 11 6 5", "PROC ccc EXITED 9 3 3", "CPU 0 11 6"])


@pytest.mark.parametrize("scope,lines", [("LIVE", ["2 TOP bbb 0 0"]), ("ALL", ["2 TOP aaa 1 100", "2 TOP bbb 0 0"])])
def test_a_process_of_age_zero(scope, lines):
    # FCFS. bbb is created at 2 by the SPAWN before the TOP: its age is 0 and its share 0. aaa exited at 1.
    spec = spec_of(cpus=1, policy="FCFS", features={"top": {"scope": scope, "order": "CPU"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1
        SPAWN at=2 name=bbb prio=5 prog=C1
        TOP at=2 n=3
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 EXIT aaa", "2 ARRIVE bbb"] + lines + [
        "2 DISPATCH bbb 0", "3 EXIT bbb", "END 3", "PROC aaa EXITED 1 1 0", "PROC bbb EXITED 3 1 0", "CPU 0 2 2"]


def test_top_smoke_and_witnesses():
    smoke(["top"], n_specs=8, n_workloads=8)
    smoke(["top", "kill", "fork", "memory", "switchcost"], n_specs=8, n_workloads=8, seed=2)
    found = witnessed_changes("top")
    assert found.get("add", 0) >= 8, found
    assert found.get("A TOP command", 0) >= 6 and found.get("The lines of a TOP command", 0) >= 6, found
