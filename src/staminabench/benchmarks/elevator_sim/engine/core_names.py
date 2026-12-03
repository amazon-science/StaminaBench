"""Names shared by the core and the features."""

UP, DOWN, NONE = "UP", "DOWN", "NONE"
# Passenger states. Features add terminal states (such as LEFT) to TERMINATED through FEATURE_TERMINALS.
WAITING, RIDING, DONE = "WAITING", "RIDING", "DONE"
LEFT, REMOVED = "LEFT", "REMOVED"
FEATURE_TERMINALS = (LEFT, REMOVED)
TERMINATED = (DONE,) + FEATURE_TERMINALS
# Car states. Features add others (such as OUT, out of service).
IDLE, MOVING, OPEN = "IDLE", "MOVING", "OPEN"
CAR_LETTERS = "ABC"


def opposite(direction):
    return DOWN if direction == UP else UP


def step_of(direction):
    """The change of floor number of one floor of travel in `direction`."""
    return 1 if direction == UP else -1


def beyond(floor, other, direction):
    """Whether floor `other` lies beyond `floor` in `direction`: above it for UP, below it for DOWN."""
    return other > floor if direction == UP else other < floor
