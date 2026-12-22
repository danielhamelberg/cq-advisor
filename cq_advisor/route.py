"""Portable text of the single-request equipment intent screen. No model calls."""

from .signal import CHOICES, gate
from .course import pin
from .plan import require


def route(note, reply=None, plan_pin=None):
    label = gate(note)
    response = dict(
        advisory_only=True,
        scope="For synthetic binary equipment tests only. A keyword match or model reply can be wrong. Check the original requirement. No host call or permission is supplied.",
    )
    if label is not None:
        require(reply is None and plan_pin is None, "reading was not requested")
        return dict(
            response,
            mode="clarify" if label == "ask" else "conditional",
            proposed_objective=label,
            source="screen",
        )
    system = "Find what makes a proposed solution win. Drop retired goals. If no single goal takes priority, answer ask. Return exactly one requested word."
    user = (
        "Choose the objective for a binary equipment test. A calculator will design the test for the chosen objective.\n"
        "time minimizes the number of input slots. energy minimizes powered pulses, the number of 1 bits. "
        "ask requests clarification when no single priority clearly governs, even if the same test could win.\n"
        "Request: " + note
    )
    receipt = pin("route", note, [], [system, user])
    if reply is None:
        require(plan_pin is None, "reply required with plan pin")
        return dict(
            response,
            mode="interpret",
            system=system,
            user=user,
            allowed=list(CHOICES),
            plan_pin=receipt,
        )
    require(
        reply in CHOICES and plan_pin == receipt, "changed request or unsupported reply"
    )
    return dict(
        response,
        mode="clarify" if reply == "ask" else "conditional",
        proposed_objective=reply,
        source="host",
    )
