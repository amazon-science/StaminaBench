"""Promotion (see engine/features/promote.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

SCOPES = ("ROUTE", "END", "START")
MODES = ("SET", "RAISE")


def scope_text(scope: str) -> str:
    return {"ROUTE": "for the rest of its route",
            "END": "only until it ends its next operation",
            "START": "only until it starts its next operation"}[scope]


def given_text(p, base: str) -> str:
    """The priority that a P step with priority k gives, from the priority `base`."""
    return "k" if p["mode"] == "SET" else f"the more urgent of k and {base}"


class PromoteDef(FeatureDef):
    NAME = "promote"
    TITLE = "Promotion"
    ADDED = "Jobs can now change their priority with the new step P"

    def sample_params(self, spec, rnd):
        return {"scope": rnd.choice(SCOPES), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        scope = rnd.choice([s for s in SCOPES if s != p["scope"]])
        verb = "changes the priority of the job" if scope == "ROUTE" else "promotes the job"
        old = "changing its priority" if p["scope"] == "ROUTE" else "promoting it"
        changes = [ParamChange("scope", scope, f"A P step now {verb} {scope_text(scope)}, instead of {old} "
                                               f"{scope_text(p['scope'])}")]
        if p["mode"] == "SET":
            changes.append(ParamChange("mode", "RAISE", "A P step now never makes a job less urgent, instead of giving "
                                                        "it the priority of the step"))
        else:
            changes.append(ParamChange("mode", "SET", "A P step now gives a job the priority of the step also when "
                                                      "that priority is less urgent"))
        return changes

    def section(self, spec, p):
        never = (" So a P step never makes a job less urgent." if p["mode"] == "RAISE" else "")
        if p["scope"] == "ROUTE":
            expedite = (" An EXPEDITE command sets it again (see Expedite)." if spec.has("expedite") else "")
            return ("A P step with priority k changes the priority of the job for the rest of its route: right after "
                    f"its `PROMOTED` event, the priority of the job becomes {given_text(p, 'its priority')}.{never} "
                    f"The new priority counts at once, for every rule that reads the priority or the urgency of the "
                    f"job.{expedite}")
        end = ("right after its `FINISH` event at the end of that operation" if p["scope"] == "END" else
               "right after its `START` event for that operation")
        if p["scope"] == "END":
            stays = (" A promoted job that leaves its machine before it ends the operation, such as a preempted job, "
                     "stays promoted until it ends the operation." if spec.preempts() else
                     " A promoted job that leaves its machine before it ends the operation stays promoted until it "
                     "ends the operation.")
        else:
            stays = (" A job that has started the operation is no longer promoted, also when it leaves the machine "
                     "before it ends the operation.")
        expedite = (" An EXPEDITE command for a promoted job changes its priority (see Expedite); while the job is "
                    "promoted, its effective priority still follows the rule of the Jobs section on promoted jobs."
                    if spec.has("expedite") else "")
        verb = "ends" if p["scope"] == "END" else "starts"
        reroute = (" A new route does not end a promotion: when a REROUTE command replaces the operation that follows "
                   "the P step while the job is promoted (see Rerouting), the first operation of the new route takes "
                   f"its place, and the job stays promoted until it {verb} that operation." if spec.has("reroute")
                   else "")
        outsourced = ""
        if spec.has("outsourcing"):
            event, later = (("`FINISH`", "at the end of a later operation") if p["scope"] == "END" else
                            ("`START`", "for a later operation"))
            outsourced = (f" An outsourced operation (see Outsourcing) has no {event} event, so it does not end a "
                          f"promotion: the job stays promoted until right after its next {event} event, {later}. "
                          "When the job takes another P step while it is still promoted, the new step promotes it with "
                          "its own priority k from its `PROMOTED` event on, in place of the old one.")
        created = ((["a child of an S step (see Splitting)"] if spec.has("split") else [])
                   + (["a replacement (see Replacement)"] if spec.has("replace") else []))
        many = len(created) > 1
        new = (f" Only the job that takes the P step is promoted: {and_list(created)} {'are' if many else 'is'} not "
               f"promoted when {'they are' if many else 'it is'} created, whatever the job that "
               f"{'they come' if many else 'it comes'} from." if created else "")
        return (f"A P step with priority k promotes the job until it {verb} its next operation, the operation that "
                f"follows the P step in its route: the job is promoted from its `PROMOTED` event until {end}. The "
                "priority of the job does not change: while the job is promoted, its effective priority changes by the "
                f"rule of the Jobs section on promoted jobs.{never}{stays}{reroute}{outsourced}{expedite}{new}")

    def priority_rule(self, spec, p):
        if p["scope"] == "ROUTE":
            return None
        return ("While a job is promoted by a P step with priority k (see Promotion), its effective priority is "
                f"{given_text(p, 'its effective priority by the rules before this one')}.")

    def workload_notes(self, spec, p):
        return ["In the step `P<k>`, k is a priority, a number from 1 to 9."]

    def events(self, spec, p):
        return [Event("PROMOTED", "job, priority", "The job took a P step with the priority.")]

    def steps(self, spec, p):
        return ["`P<k>`: promote the job with priority k (see Promotion). The simulator writes `PROMOTED <job> <k>`, "
                "and the job goes on with its route."]

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.85 if focus else 0.45):
                route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"P{gen.rnd.randint(1, 9)}")
        return route
