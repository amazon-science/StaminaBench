"""Wspt: the rule WSPT, weighted shortest processing time. A queued job's ratio is its ticks left divided by the weight
of its effective priority (a table by urgency); the smallest ratio comes first. By a parameter, the more urgent of
two jobs with equal ratios comes first."""

from fractions import Fraction

from ..feature import Feature


def urgency(sim, job, ties):
    """The part of the sort key of the rules WSPT, LPT and SRPT that, when `ties` is URGENT, puts the more urgent of
    two jobs that the rule ranks equal first."""
    return -sim.rank(job) if ties == "URGENT" else 0


class Wspt(Feature):
    NAME = "wspt"
    RULES = ("WSPT",)

    def weight(self, job):
        """The weights are listed from the least urgent priority to the most urgent one."""
        return self.params["weights"][self.sim.rank(job) - 1]

    def order(self, queue, station):
        # A Fraction compares a / v with b / w exactly, as the cross-multiplication a × w with b × v does.
        return self.sim.ranked(queue, lambda j: (Fraction(j.left, self.weight(j)),
                                                 urgency(self.sim, j, self.params["ties"])))
