"""Names shared by the core and the features."""

# Order states. Features add terminal states (such as CANCELLED) to TERMINATED through FEATURE_TERMINALS.
OPEN, SHIPPED = "OPEN", "SHIPPED"
CANCELLED, REJECTED, CLOSED = "CANCELLED", "REJECTED", "CLOSED"
FEATURE_TERMINALS = (CANCELLED, REJECTED, CLOSED)
TERMINATED = (SHIPPED,) + FEATURE_TERMINALS
# Picker states. Features add others (such as AWAY, on a break).
IDLE, BUSY = "IDLE", "BUSY"
# Task states: waiting in the task queue, being picked, picked, or dropped before it was picked.
WAITING, PICKING, DONE, DROPPED = "WAITING", "PICKING", "DONE", "DROPPED"
PICKER_NAMES = ("P1", "P2", "P3", "P4")


def lot_name(lot):
    return f"L{lot.number}"


def task_name(task):
    return f"T{task.number}"
