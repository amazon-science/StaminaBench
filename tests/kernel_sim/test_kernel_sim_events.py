"""Event flags on hand-checked workloads, derived from the texts of the Event flags section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def flag_spec(cpus, modes, pick="FIFO", **features):
    return spec_of(cpus=cpus, policy="FCFS", features={"events": {"modes": modes, "pick": pick}, **features})


def test_manual_flag_wakes_all_waiters_and_stays_set_until_reset():
    # wa and wb wait for flag 1 (manual) from t1 and t2. st sets it at t3: both wake, in the order in which they
    # began to wait. st's G1 at t4 finds the flag set and goes on. The RESET at t5 clears it, so that wc blocks at
    # t7 until sd sets it again at t9.
    out = run(flag_spec(3, ("MANUAL", "AUTO")), """
        SPAWN at=0 name=wa prio=5 prog=C1,G1,C1
        SPAWN at=0 name=wb prio=5 prog=C2,G1,C1
        SPAWN at=0 name=st prio=5 prog=C3,H1,C1,G1,C1
        RESET at=5 flag=1
        SPAWN at=6 name=wc prio=5 prog=C1,G1,C1
        SPAWN at=6 name=sd prio=5 prog=C3,H1,C1
    """)
    assert out == [
        "0 ARRIVE wa", "0 ARRIVE wb", "0 ARRIVE st", "0 DISPATCH wa 0", "0 DISPATCH wb 1", "0 DISPATCH st 2",
        "1 BLOCK wa FLAG", "2 BLOCK wb FLAG",
        "3 FLAG_SET st 1", "3 WAKE wa", "3 WAKE wb", "3 DISPATCH wa 0", "3 DISPATCH wb 1",
        "4 EXIT wa", "4 EXIT wb",
        "5 EXIT st", "5 FLAG_RESET 1",
        "6 ARRIVE wc", "6 ARRIVE sd", "6 DISPATCH wc 0", "6 DISPATCH sd 1",
        "7 BLOCK wc FLAG",
        "9 FLAG_SET sd 1", "9 WAKE wc", "9 DISPATCH wc 0",
        "10 EXIT wc", "10 EXIT sd",
        "END 10", "PROC wa EXITED 4 2 0", "PROC wb EXITED 4 3 0", "PROC st EXITED 5 5 0", "PROC wc EXITED 10 2 0",
        "PROC sd EXITED 10 4 0", "CPU 0 4 4", "CPU 1 7 3", "CPU 2 5 1",
        "FLAG 1 SET -", "FLAG 2 CLEAR -",
    ]


AUTO_WORKLOAD = """
    SPAWN at=0 name=set prio=5 prog=C1,H2,C1,H2,C6,H2,C1
    SPAWN at=0 name=ga prio=2 prog=C3,G2,C1,G2,C1
    SPAWN at=1 name=gb prio=8 prog=C3,G2,C1
    SPAWN at=9 name=fin prio=5 prog=C1,H2,C1
"""


def test_automatic_flag_lets_one_waiter_go():
    # Flag 2 is automatic. set sets it at t1 with no waiter, and again at t2, when it stays set. ga's first G2 at t3
    # clears it and goes on; its second G2 at t4 blocks, and so does gb's at t7. set's third H2 at t8 lets the most
    # urgent waiter go, gb (8), and the flag stays clear; fin's H2 at t10 lets ga go.
    out = run(flag_spec(2, ("MANUAL", "AUTO"), pick="PRIORITY"), AUTO_WORKLOAD)
    assert out == [
        "0 ARRIVE set", "0 ARRIVE ga", "0 DISPATCH set 0", "0 DISPATCH ga 1",
        "1 FLAG_SET set 2", "1 ARRIVE gb",
        "2 FLAG_SET set 2",
        "4 BLOCK ga FLAG", "4 DISPATCH gb 1",
        "7 BLOCK gb FLAG",
        "8 FLAG_SET set 2", "8 WAKE gb", "8 DISPATCH gb 1",
        "9 EXIT set", "9 EXIT gb", "9 ARRIVE fin", "9 DISPATCH fin 0",
        "10 FLAG_SET fin 2", "10 WAKE ga", "10 DISPATCH ga 1",
        "11 EXIT fin", "11 EXIT ga",
        "END 11", "PROC set EXITED 9 9 0", "PROC ga EXITED 11 5 0", "PROC gb EXITED 9 4 3", "PROC fin EXITED 11 2 0",
        "CPU 0 11 2", "CPU 1 9 4",
        "FLAG 1 CLEAR -", "FLAG 2 CLEAR -",
    ]


def test_fifo_pick_lets_the_first_waiter_go():
    # With FIFO, set's H2 at t8 lets ga go, which began to wait first.
    out = run(flag_spec(2, ("MANUAL", "AUTO"), pick="FIFO"), AUTO_WORKLOAD)
    assert out[10:12] == ["8 FLAG_SET set 2", "8 WAKE ga"]


def test_stopped_and_pending_waiters_use_up_their_wakeup():
    # aa and bb wait for flag 2 (automatic), cc for flag 1 (manual). aa is stopped and cc's kill is pending at t4.
    # hh's first H2 at t7 lets aa go, which enters STOPPED without WAKE, and the flag stays clear; the second H2 at
    # t8 lets bb go. The H1 at t9 sets flag 1 and ends cc's wait: cc is killed instead of waking.
    spec = flag_spec(1, ("MANUAL", "AUTO"), stop={"cont_queue": "HEAD", "slice": "NEW"}, kill={"blocked": "ON_WAKE"})
    out = run(spec, """
        SPAWN at=0 name=aa prio=5 prog=C1,G2,C1
        SPAWN at=0 name=bb prio=5 prog=C1,G2,C1
        SPAWN at=0 name=cc prio=5 prog=C1,G1,C1
        SPAWN at=0 name=hh prio=5 prog=C4,H2,C1,H2,C1,H1,C1
        STOP at=4 name=aa
        KILL at=4 name=cc
        CONT at=12 name=aa
    """)
    assert out == [
        "0 ARRIVE aa", "0 ARRIVE bb", "0 ARRIVE cc", "0 ARRIVE hh", "0 DISPATCH aa 0",
        "1 BLOCK aa FLAG", "1 DISPATCH bb 0",
        "2 BLOCK bb FLAG", "2 DISPATCH cc 0",
        "3 BLOCK cc FLAG", "3 DISPATCH hh 0",
        "4 STOPPED aa", "4 KILL_PENDING cc",
        "7 FLAG_SET hh 2",
        "8 FLAG_SET hh 2", "8 WAKE bb",
        "9 FLAG_SET hh 1", "9 KILLED cc",
        "10 EXIT hh", "10 DISPATCH bb 0",
        "11 EXIT bb",
        "12 CONTINUED aa", "12 DISPATCH aa 0",
        "13 EXIT aa",
        "END 13", "PROC aa EXITED 13 2 0", "PROC bb EXITED 11 2 3", "PROC cc KILLED 9 1 2", "PROC hh EXITED 10 7 3",
        "CPU 0 12 6",
        "FLAG 1 SET -", "FLAG 2 CLEAR -",
    ]


def test_terminated_waiter_leaves_the_list():
    # xa, xb and xc wait for flag 1 in this order; the kill of xb at t5 takes it out of the list. Nothing sets the
    # flag, so the simulation runs to the horizon, and the report lists the two waiters left, in order.
    out = run(flag_spec(1, ("AUTO", "AUTO"), kill={"blocked": "NOW"}), """
        SPAWN at=0 name=xa prio=5 prog=C1,G1,C1
        SPAWN at=0 name=xb prio=5 prog=C1,G1,C1
        SPAWN at=0 name=xc prio=5 prog=C1,G1,C1
        KILL at=5 name=xb
    """)
    assert out == [
        "0 ARRIVE xa", "0 ARRIVE xb", "0 ARRIVE xc", "0 DISPATCH xa 0",
        "1 BLOCK xa FLAG", "1 DISPATCH xb 0",
        "2 BLOCK xb FLAG", "2 DISPATCH xc 0",
        "3 BLOCK xc FLAG",
        "5 KILLED xb",
        "END 400", "PROC xa BLOCKED - 1 0", "PROC xb KILLED 5 1 1", "PROC xc BLOCKED - 1 2", "CPU 0 3 3",
        "FLAG 1 CLEAR xa,xc", "FLAG 2 CLEAR -",
    ]


def test_waiter_killed_by_an_earlier_wakeup_is_skipped():
    # pa waits for flag 1 (manual) from t2, its kill pending from t3; its child pa.1 waits from t6. qu's H1 at t7
    # ends pa's wait first: pa is killed instead of waking, and its clean-up kills its live child pa.1 (orphans).
    # pa.1 has terminated before its turn, so it is skipped: no WAKE.
    spec = spec_of(cpus=1, policy="RR", features={"events": {"modes": ("MANUAL", "AUTO"), "pick": "FIFO"},
                                                   "fork": {"child_prio": "SAME", "child_queue": "TAIL"},
                                                   "kill": {"blocked": "ON_WAKE"}, "orphans": {"mode": "KILL"}})
    out = run(spec, """
        SPAWN at=0 name=pa prio=5 prog=C1,F,C1,G1,C1
        SPAWN at=0 name=qu prio=5 prog=C4,H1,C1
        KILL at=3 name=pa
    """)
    assert out[:out.index("END 8") + 1] == [
        "0 ARRIVE pa", "0 ARRIVE qu", "0 DISPATCH pa 0",
        "1 FORK pa pa.1",
        "2 BLOCK pa FLAG", "2 DISPATCH qu 0",
        "3 KILL_PENDING pa",
        "5 EXPIRE qu", "5 DISPATCH pa.1 0",
        "6 BLOCK pa.1 FLAG", "6 DISPATCH qu 0",
        "7 FLAG_SET qu 1", "7 KILLED pa", "7 KILLED pa.1",
        "8 EXIT qu",
        "END 8",
    ]
    assert out[-2:] == ["FLAG 1 SET -", "FLAG 2 CLEAR -"]


def test_smoke():
    smoke(["events"])
    smoke(["events", "kill", "stop", "wakeboost", "fork"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("events", n_specs=10)
    modes = sum(n for key, n in found.items() if key.startswith("Event flag "))
    assert found.get("add", 0) >= 8, found
    assert modes >= 7, found
    assert found.get("An automatic flag that is set while processes wait for it", 0) >= 5, found
