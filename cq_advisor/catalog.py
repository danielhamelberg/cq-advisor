"""Public CLI inventory. Only these fixed module and function names may be loaded."""

from typing import NamedTuple

REFERENCE = "skills/cq-experiment/reference.md"
DEFAULT_LIMIT = 2_000_000


class Command(NamedTuple):
    purpose: str
    handler: str
    example: str = ""
    guide: str = REFERENCE
    limit: int = DEFAULT_LIMIT
    whole_request: bool = False


# Relative modules live under cq_advisor. Package-level handlers accept a single
# request object. The default experiment planner is also available as "plan".
COMMANDS = {
    "plan": Command("Choose the next probe or stop under a hard budget", ".plan.advise", "examples/dispatch.json"),
    "replay": Command("Recheck a plan against a case-bound observation log", ".session.replay"),
    "acceptance": Command("Model the payoff of a host refusal threshold", ".acceptance.compare"),
    "reach": Command("Find outcomes that no affordable probe set can establish", ".reach.inspect"),
    "discover": Command("Distinguish numerical rules on a finite input grid", ".design.synthesize"),
    "frame": Command("Check the objective, constraints and progress before spending", ".intake.frame", "examples/brief.json"),
    "allowance": Command("Reserve worst-case verification costs across groups of three", "guard74.advisor.advise", "guard74/example.json", "ALLOWANCE-GUIDE.md", whole_request=True),
    "swap": Command("Check corrections to a one-to-one assignment", "switch74.advisor.advise", "switch74/example.json", "SWAP-GUIDE.md", whole_request=True),
    "group": Command("Choose subsets for all-pass checks at a fixed price", "batch73.advisor.advise", "batch73/example.json", "GROUP-GUIDE.md", 65_536, True),
    "worth": Command("Bound the value of learning before paying for it", "ceiling72.advisor.advise", "ceiling72/example.json", "WORTH-GUIDE.md", 262_144, True),
    "batches": Command("Calibrate a vote or skip calls that cannot change it", "vote71.advisor.advise", "vote71/example.json", "BATCH-GUIDE.md", 262_144, True),
    "stress": Command("Find exceptions that could overturn a decision", "pressure70.engine.advise", "pressure70/example.json", "EXCEPTION-GUIDE.md", whole_request=True),
    "decide": Command("Choose checks for a decision valid under all remaining outcomes", "decision70.advisor.advise", "decision70/example.json", "DECISION-GUIDE.md", 262_144, True),
    "match": Command("Price one verified link in a one-to-one assignment", "links69.api.advise", "links69/example.json", "MATCH-GUIDE.md", 65_536, True),
    "measure": Command("Compare shared numerical checks with keeping the current answer", "scope68.measure.advise", "scope68/example.json", "MEASURE-GUIDE.md", whole_request=True),
    "retry": Command("Allocate up to two attempts, optionally protecting a queued backup", "retry67.engine.advise", "retry67/example.json", "RETRY-CHECK.md", 65_536, True),
    "probe": Command("Rank equal-cost tests for distinct failures", ".probe.advise", guide="PROBE-GUIDE.md", whole_request=True),
    "collision": Command("Expose conflicting requirements for identical inputs", ".collision.advise", guide="COLLISION-GUIDE.md", whole_request=True),
    "consult": Command("Price optional calls using paired historical evidence", ".consult.advise", guide="CONSULT-GUIDE.md", whole_request=True),
    "handoff": Command("Plan tests across two stages with different access", ".handoff.advise", guide="HANDOFF-21.md"),
    "order": Command("Check a proposed ordering rule on synthetic records", ".export_plan.advise"),
    "recover": Command("Recover the answer, winner, trace or cost of a first-hit scan", ".recover.advise"),
    "headroom": Command("Bound the attainable gain from selecting between methods", ".headroom.advise"),
    "amortize": Command("Choose when to pay setup costs for repeated work", ".amortize.advise"),
    "quota": Command("Check a threshold by purchasing whole blocks of records", ".quota.recommend"),
    "ledger": Command("Price evidence reuse against a direct lookup", ".ledger.advise"),
    "migrate": Command("Check a proposed mapping against scoped examples", ".migrate.recommend"),
    "remap": Command("Disambiguate a mapping with a short series of tests", ".remap.recommend"),
    "derive": Command("Test a numerical answer or the rule that produced it", ".derive.advise"),
    "fees": Command("Compare first tests when later prices may change", ".feeplan.advise"),
    "place": Command("Diagnose sensitivity to the order of two alternatives", ".workorders.place"),
    "pool": Command("Compare direct selection with one noisy check", ".pool_tool.explore"),
    "configure": Command("Plan tests while reserving the cost of a final configuration", ".configure.configure"),
    "price": Command("Price an inquiry against worst-case regret", ".price.advise"),
    "schedule": Command("Check for a common optimum across scheduling objectives", ".schedule.schedule"),
    "rehearse": Command("Compare a simulated policy against simple controls", ".rehearse.rehearse"),
    "joint": Command("Compare asking first, measuring first and stopping", ".joint.advise"),
    "route": Command("Screen the stated objective of a binary equipment test", ".route.route"),
    "repair": Command("Discriminate between supplied arithmetic patches", ".repair.analyze"),
    "mend": Command("Generate bounded arithmetic repairs from a short log", ".mend.propose"),
    "portfolio": Command("Compare feasible project selections", ".portfolio.propose"),
    "clarify": Command("Identify which preference could change a project selection", ".clarify.recommend"),
    "metrics": Command("Check which metric a channel comparison requires", ".guard.assess"),
    "scope": Command("Identify shared actions and unresolved preferences", ".scope.check"),
    "clauses": Command("Trace the proposed metric to a source clause", ".screening.briefs"),
    "omission": Command("Price a check for historical misses and false alarms", ".screening.failures"),
    "adapter": Command("Compare paired development records", ".screening.development"),
    "horizon": Command("Compare early measurements across a queue of related jobs", ".horizon.solve"),
    "maintenance": Command("Price a diagnostic before a maintenance decision", ".interface.maintenance"),
    "stream": Command("Price inspection when repeated reports may be dependent", ".interface.stream"),
    "dialect": Command("Distinguish bounded CSV reader settings", ".interface.dialect"),
    "omitted": Command("Assess decisions when some mechanisms may be unlisted", ".course.omitted"),
    "signal": Command("Design a test for two binary controllers", ".course.signal"),
    "witness": Command("Seek a disagreement between two text formatters", ".course.witness"),
    "robust": Command("Plan for one potentially unreliable source family", ".guard.source_check"),
    "recognize": Command("Try a three-source shortcut before robust planning", ".guard.source_check", "examples/robust.json"),
    "response": Command("Distinguish discrete-time response laws", ".response.propose"),
}


def describe(name):
    command = COMMANDS[name]
    return dict(
        purpose=command.purpose,
        example=command.example or f"examples/{name}.json",
        guide=command.guide,
        max_bytes=command.limit,
        usage=f"python -B -m cq_advisor {name}" + (" [--protect NAME]" if name == "retry" else ""),
    )
