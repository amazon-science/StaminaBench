"""Names shared by the core and the features."""

# Packet states. WAITING: in the ingress queue, waiting for the forwarding step; QUEUED: in the queue of a port;
# SENDING: being sent by a port. Features add terminal states (such as DELIVERED) through FEATURE_TERMINALS.
WAITING, QUEUED, SENDING, SENT, DROPPED = "WAITING", "QUEUED", "SENDING", "SENT", "DROPPED"
DELIVERED = "DELIVERED"
FEATURE_TERMINALS = (DELIVERED,)
TERMINATED = (SENT, DROPPED) + FEATURE_TERMINALS
# Port states. Features add others (such as DOWN).
IDLE, BUSY = "IDLE", "BUSY"
PORT_NAMES = ("P1", "P2", "P3", "P4")
# Drop reasons of the core.
NOPORT, NOROUTE, FULL, PUSHED = "NOPORT", "NOROUTE", "FULL", "PUSHED"


def packet_name(packet):
    return f"#{packet.number}"


def address_text(value):
    """A 32-bit address as a dotted quad."""
    return ".".join(str((value >> shift) & 255) for shift in (24, 16, 8, 0))


def parse_address(text):
    a, b, c, d = (int(x) for x in text.split("."))
    return (a << 24) | (b << 16) | (c << 8) | d


def net_text(net, length):
    return f"{address_text(net)}/{length}"


def parse_net(text):
    address, length = text.split("/")
    return parse_address(address), int(length)


def matches(address, net, length):
    """Whether the first `length` bits of `address` equal those of `net`."""
    if length == 0:
        return True
    shift = 32 - length
    return (address >> shift) == (net >> shift)
