"""Portable smoke test. No execution of host proposals."""

from pathlib import Path
import json
import subprocess
import sys


def invoke(name, command=(), change=None, expected=0):
    root = Path(__file__).resolve().parent
    request = json.loads((root / "examples" / (name + ".json")).read_bytes())
    if change:
        change(request)
    run = subprocess.run(
        [sys.executable, "-B", "-m", "cq_advisor", *command],
        cwd=root,
        input=json.dumps(request).encode(),
        capture_output=True,
        timeout=10,
    )
    if run.returncode != expected:
        raise ValueError("Unexpected CLI exit", name, command, run.returncode, run.stderr[:500], run.stdout[:500])
    return json.loads(run.stdout)


def check_handoff():
    def first(q):
        q["history"] = q["history"][:1]

    def both(q):
        q["history"].pop()

    def lost(q):
        both(q)
        q["history"][1]["value"] = None

    def stale(q):
        q["history"][2]["revision"] += 1

    def overspent(q):
        q["budget"] = 2

    def unknown(q):
        both(q)
        q["history"][1]["value"] = "unknown"

    start = invoke("handoff", ["handoff"])
    brief = invoke("handoff", ["handoff"], lambda q: q.update(budget=2))
    next_step = invoke("handoff_revised", ["handoff"], first)
    delivery = invoke("handoff_revised", ["handoff"], both)
    withdrawal = invoke("handoff_revised", ["handoff"])
    pending = invoke("handoff_revised", ["handoff"], lost)
    conflict = invoke("handoff_revised", ["handoff"], unknown)
    return [
        start["advisory_only"] and start["provisional"],
        start["test"] == "source_header" and start["charge"] == 1,
        start["resolved_weight"] == 4 and start["weighted_cost"] == 12,
        not any(b["agreement"] for b in start["branches"]),
        brief["mode"] == "unresolved" and brief["test"] is None,
        next_step["test"] == "output_header" and next_step["desk"] == 2,
        delivery["mode"] == "inactive" and delivery["decision"] == "review_mapping",
        withdrawal["active"] == ["output_record"] and withdrawal["spent"] == 3,
        withdrawal["mode"] == "unresolved" and withdrawal["decision"] is None,
        pending["mode"] == "review" and pending["charge"] == 0,
        conflict["reason"] == "contradiction" and not conflict["survivors"],
        invoke("handoff_revised", ["handoff"], stale, expected=2)["mode"] == "review",
        invoke("handoff_revised", ["handoff"], overspent, expected=2)["mode"] == "review",
    ]


def check_order():
    def first(q):
        q["history"].pop()

    def lost(q):
        q["history"][-1]["order"] = None

    def conflict(q):
        q["history"][-1]["order"] = [3, 2, 1, 4, 0]

    def full(q):
        q.update(
            budget=8,
            history=[
                dict(
                    source=q["source"],
                    revision=q["revision"],
                    reference=str(i),
                    paid=False,
                    rows=[[0, 0, 0]] * 5,
                    order=list(range(5)),
                )
                for i in range(32)
            ],
        )

    capped = invoke("order", ["order"], full)
    start = invoke("order", ["order"])
    step = invoke("order_checked", ["order"], first)
    done = invoke("order_checked", ["order"])
    missing = invoke("order_checked", ["order"], lost)
    mismatch = invoke("order_checked", ["order"], conflict)
    return [
        capped["reason"] == "history_full" and capped["mode"] == "unresolved",
        capped["receipt_slots"] == capped["charge"] == 0 and capped["remaining"] == 8,
        start["probe"] == [[1, 0, 0], [1, 1, 1], [1, 2, 2], [1, None, None], [1, 0, 0]],
        start["strategy"] == "protected" and start["charge"] == 1,
        step["probe"] == [[None, 1, 1], [2, 1, 1], [1, 1, 1], [0, 1, 1], [None, 1, 1]],
        step["spec"] is None and step["spent"] == step["remaining"] == 1,
        done["advisory_only"] and done["mode"] == "inactive" and done["charge"] == 0,
        done["clause"] == "ORDER BY a ASC NULLS LAST, i ASC",
        missing["unavailable"] == 1 and missing["spent"] == 2,
        missing["mode"] == "unresolved" and missing["clause"] is None,
        mismatch["mode"] == "review" and mismatch["clause"] is None,
        invoke("order", ["order"], lambda q: q.update(hint=None), 2)["mode"]
        == "review",
        invoke("order_checked", ["order"], lambda q: q.update(revision=2), 2)["mode"]
        == "review",
        invoke("order_checked", ["order"], lambda q: q.update(challenged=True))[
            "clause"
        ]
        is None,
        invoke("order", ["order"], lambda q: q.update(strategy="discover", budget=5))[
            "mode"
        ]
        == "experiment",
    ]


def check_opportunity():
    def separate(q):
        q["records"][0]["seen"] = "distinct"

    def negative(q):
        q["budget"] -= 1
        q["receipts"].append(dict(q["receipts"][0], sensor=2, bit=False))

    def positive(q):
        q["budget"] -= 1
        q["receipts"].append(dict(q["receipts"][0], sensor=2, bit=True))

    def stale(q):
        q["revision"] += 1

    def short(q):
        separate(q)
        q["cap"] -= 1

    def duplicate(q):
        q["records"][1]["unit"] = q["records"][0]["unit"]

    same = invoke("headroom", ["headroom"])
    split = invoke("headroom", ["headroom"], separate)
    replay = invoke("recover", ["recover"])
    miss = invoke("recover", ["recover"], negative)
    hit = invoke("recover", ["recover"], positive)
    return [
        same["mode"] == "inactive" and same["advisory_only"],
        same["value"] == same["direct_value"] == 20,
        same["clairvoyant"] == 22 and same["minimum_target_cost"] is None,
        same["reason"] == "indistinguishable_cases",
        split["mode"] == "experiment" and split["gain"] == 2,
        split["minimum_target_cost"] == split["cost"] == 11,
        split["impacts"] == dict(wins=2, ties=2, losses=0, added=2, lost=0),
        invoke("headroom", ["headroom"], short)["mode"] == "inactive",
        invoke("headroom", ["headroom"], duplicate, 2)["mode"] == "review",
        invoke("headroom", ["headroom"], lambda q: q.update(scope="live"), 2)["mode"]
        == "review",
        replay["mode"] == "experiment" and replay["probe"] == 2,
        replay["result"]["answer"] and not replay["resolved"]["trace"],
        replay["min_new_cost"] == 4 and replay["expected_new_cost"] == "14/5",
        replay["possible_costs"] == [1, 4, 6] and replay["charge"] == 1,
        invoke("recover", ["recover"], lambda q: q.update(goal="answer"))["mode"]
        == "inactive",
        invoke("recover", ["recover"], lambda q: q.update(budget=3))["mode"]
        == "unresolved",
        miss["probe"] == 3 and miss["min_new_cost"] == 3,
        hit["mode"] == "inactive" and hit["result"]["trace"] == [[2, True]],
        hit["result"]["cost"] == 1 and hit["min_new_cost"] == 0,
        invoke("recover", ["recover"], stale, 2)["mode"] == "review",
    ]


def main():
    import csv

    from cq_advisor.repair import calculate, parse

    demo = invoke("dialect", ["dialect"])
    sample = dict(
        delimiter=";",
        quotechar="~",
        escapechar="!",
        doublequote=True,
        skipinitialspace=False,
    )
    row = next(csv.reader([demo["probe"]], **sample))

    def replay_csv(reading):
        return invoke(
            "dialect",
            ["dialect"],
            lambda r: r.update(
                history=[dict(probe=demo["probe"], reading=reading, source="demo")]
            ),
        )

    absent = next(csv.reader([demo["probe"]], **dict(sample, escapechar=None)))
    withheld = replay_csv(absent)
    charges = invoke("stream", ["stream"])["job_charges"]

    first = invoke("dispatch")

    def update(request):
        request["observations"].append(
            dict(probe="trace", value="hit", source="demo#2")
        )

    second = invoke("dispatch", change=update)

    def invalid(request):
        request["operator_key"] = "forbidden"

    selected = invoke("repair", ["repair"])
    submitted = invoke("repair", ["repair"], lambda r: r.update(test="Z", value=5))
    conflict = invoke("repair", ["repair"], lambda r: r.update(test="Z", value=-2))
    observations = []
    for step in range(3):
        mend = invoke("mend", ["mend"], lambda r: r.update(observations=observations))
        action = mend["action"]
        if "probe" not in action:
            break
        x, y = action["probe"]
        if step >= 2 or [x, y] in [row[:2] for row in observations]:
            raise ValueError("unexpected test")
        observations.append([x, y, max(x, y)])
    tree = parse(action["patch"])
    forecast = invoke("acceptance", ["acceptance"], lambda r: r.update(threshold=0.75))
    portfolio = invoke("portfolio", ["portfolio"])
    metrics = invoke("metrics", ["metrics"])
    local = invoke("scope", ["scope"])
    plan = invoke("robust", ["robust"])
    fast = invoke("robust", ["recognize"])
    response = invoke(
        "response", ["response"], lambda r: r.update(observations=[[1, 8, 15]])
    )

    start = invoke("maintenance", ["maintenance"])

    def finish(packet):
        packet.update(
            prior_pin=start["plan_pin"],
            observation=dict(probe="X", reading="1", source="public demo"),
        )

    def switch(packet):
        finish(packet)
        packet["objective"] = "L"

    def example(name, change=None, expected=0):
        return invoke(name, [name], change, expected)

    def readback(name, root, **fields):
        return example(
            name,
            lambda c: c.update(
                history=[dict(fields, plan_pin=root["plan_pin"], source="demo")]
            ),
        )

    route = example("route")
    joint = example("joint")
    signal = example("signal")
    robust = example("omitted")
    witness = example("witness")
    schedule = example("schedule")
    strict = example("schedule", lambda r: r.update(tolerance=[0, 0]))
    rehearsal = example("rehearse")
    priced = example("price")
    better = example(
        "schedule",
        lambda c: c["case"].update(
            jobs=[[0, 1, 3, 10, 9], [0, 1, 1, 10, 10], [0, 1, 2, 1, 1], [0, 1, 3, 2, 2]]
        ),
    )
    trial = invoke("configure", ["configure"])

    def replay_config(value, pin):
        return invoke(
            "configure",
            ["configure"],
            lambda x: x.update(
                history=[
                    dict(
                        action=trial["action"], value=value, source="synthetic", pin=pin
                    )
                ]
            ),
            expected=0 if pin == trial["pin"] else 2,
        )

    zero = replay_config(0, trial["pin"])
    one = replay_config(1, trial["pin"])
    pooled = invoke("pool", ["pool"])
    committed = invoke("pool", ["pool"], lambda r: r.update(policy="commit"))

    def observe(plan, bit, **updates):
        event = dict(pin=plan["pin"], probe=plan["probe"], value=bit, source="example")
        event.update(updates)
        return lambda r: r.update(policy=plan["policy"], observation=event)

    views = invoke("place", ["place"])["presentations"]

    def paired(first, second):
        return lambda r: r.update(
            reviews={
                side: dict(pin=views[side]["pin"], answer=answer, source="example")
                for side, answer in (("original", first), ("swapped", second))
            }
        )

    ledger = invoke("ledger", ["ledger"])
    private = invoke("ledger", ["ledger"], lambda r: r.update(private_mix=True))
    migration = invoke("migrate", ["migrate"])
    adaptive = invoke("remap", ["remap"])

    def follow(letter):
        def append_event(r):
            i = adaptive["probe"]
            x = r["tests"][i]["x"]
            r["history"] = [
                dict(
                    pin=adaptive["pin"],
                    probe=i,
                    source="rail",
                    revision=7,
                    x=x,
                    y=[letter, x[0], x[1]],
                    reference="public synthetic lookup",
                )
            ]

        return append_event

    left = invoke("remap", ["remap"], follow("A"))
    right = invoke("remap", ["remap"], follow("B"))
    early = invoke("remap", ["remap"], follow("C"))
    wrong = invoke("remap", ["remap"], follow("D"))
    fees = invoke("fees", ["fees"])
    role = invoke("roles", ["derive"])
    equations = invoke("derive", ["derive"])

    def event(view, value, **extra):
        return dict(
            probe=view["probe"], pin=view["pin"], source="demo", value=value, **extra
        )

    def read_event(view, value, **extra):
        return lambda r: r.update(history=[event(view, value, **extra)])

    from cq_advisor.quota import QuotaSession

    def threshold(**changes):
        return invoke("quota", ["quota"], lambda r: r.update(changes))

    def receipt(d, sales):
        return dict(
            pin=d["pin"],
            outlet=d["outlet"],
            block=d["block"],
            source="counter",
            revision=7,
            sales=sales,
            reference="checked block",
        )

    first_check = threshold()
    hit = receipt(first_check, 4)
    next_check = threshold(history=[hit])
    complete = threshold(history=[hit, receipt(next_check, 1)])
    miss = receipt(first_check, 0)
    switched = threshold(history=[miss])
    no = threshold(history=[miss, receipt(switched, 4)])
    item = json.loads((Path(__file__).parent / "examples" / "quota.json").read_bytes())
    session = QuotaSession(**dict(item, budget=11))
    quota_start = session.offer()
    quota_step = session.observe(receipt(quota_start, 4))
    end = session.observe(receipt(quota_step, 1))
    demand = invoke("amortize", ["amortize"])

    checks = [
        *check_handoff(),
        *check_order(),
        *check_opportunity(),
        first_check["minimum"] == 5 and first_check["charge"] == 4,
        first_check["mode"] == "experiment" and first_check["name"] == "east",
        first_check["after_zero_minimum"] == 5
        and first_check["after_full_minimum"] == 2,
        next_check["charge"] == 2 and next_check["block"] == 1,
        complete["mode"] == "inactive"
        and complete["answer"] is True
        and complete["spent"] == 6,
        switched["name"] == "west" and switched["charge"] == 5,
        no["answer"] is False and no["spent"] == 9,
        threshold(budget=4)["mode"] == "unresolved",
        threshold(budget=5)["name"] == "west",
        threshold(budget=0, goal="none_met", target=7)["answer"] is True,
        invoke(
            "quota",
            ["quota"],
            lambda r: r.update(revision=8, history=[hit]),
            expected=2,
        )["mode"]
        == "review",
        quota_start["pin"] != first_check["pin"] and quota_start["advisory_only"],
        end["answer"] is True and session.evidence()["bounds"] == [[5, 5], [0, 5]],
        demand["mode"] == "wait" and demand["buy_at"] == 10,
        demand["ratio"] == "181/100" and demand["regret"] == 81,
        demand["first_strict_saving"] == 11 and demand["worst_cost"] == 271,
        invoke("amortize", ["amortize"], lambda r: r.update(objective="regret"))["mode"]
        == "prepare",
        invoke("amortize", ["amortize"], lambda r: r.update(high=10))["mode"]
        == "inactive",
        invoke("amortize", ["amortize"], lambda r: r.update(cap=189))["mode"]
        == "unresolved",
        invoke("amortize", ["amortize"], lambda r: r.update(cap=None), expected=2)[
            "mode"
        ]
        == "review",
        ledger["worst_expectation"] == "90" and ledger["worst_path"] == 130,
        invoke("ledger", ["ledger"], lambda r: r.update(cap=None), expected=2)["mode"]
        == "review",
        invoke("migrate", ["migrate"], lambda r: r.update(tests=None), expected=2)[
            "mode"
        ]
        == "review",
        invoke("remap", ["remap"], lambda r: r.update(tests=None), expected=2)["mode"]
        == "review",
        ledger["alternatives"][0]["plan"]["check"] == 2,
        private["worst_expectation"] == "449/5" and private["worst_path"] == 131,
        sorted(i["weight"] for i in private["alternatives"]) == ["1/5", "4/5"],
        invoke("ledger", ["ledger"], lambda r: r.update(cap=99))["mode"]
        == "unresolved",
        invoke("ledger", ["ledger"], lambda r: r.update(cap=100))["mode"] == "inactive",
        invoke(
            "ledger", ["ledger"], lambda r: r["records"][0].update(id="y"), expected=2
        )["mode"]
        == "review",
        migration["matched"] == [1] and migration["programs"] == 4,
        migration["mode"] == "unresolved" and migration["candidate"] == "AUBLCN",
        invoke("migrate", ["migrate"], lambda r: r.update(budget=3))["probe"] == 2,
        invoke("migrate", ["migrate"], lambda r: r.update(reading=None), expected=2)[
            "mode"
        ]
        == "review",
        invoke("migrate", ["remap"])["fixed_plan"] == [0, 1],
        invoke("remap", ["remap"], lambda r: r.update(adaptive=False))["mode"]
        == "unresolved",
        adaptive["probe"] == 0
        and adaptive["upper_bound"] == 3
        and not adaptive["fixed_plan"],
        left["probe"] == 2 and left["spent"] == 1 and left["charge"] == 2,
        right["probe"] == 1 and right["spent"] == 1 and right["charge"] == 2,
        early["mode"] == "inactive"
        and early["candidate"] == "EFANBN"
        and early["spent"] == 1,
        wrong["mode"] == "review"
        and wrong["spent"] == 1
        and wrong["candidate"] is None,
        fees["probe"] == 1 and fees["net"] == [34, 1] and fees["optimal_count"] == 3,
        fees["worst_regret"] == [0, 1] and fees["expected_fee"] == [10, 3],
        invoke("fees", ["fees"], lambda r: r.update(policy="base"))["worst_regret"]
        == [2, 3],
        invoke("fees", ["fees"], read_event(fees, 0, later=[2, 1]))["action"] == 1,
        invoke("fees", ["fees"], read_event(fees, 0, later=[1, 1]))["probe"] == 0,
        invoke("fees", ["fees"], read_event(fees, 0), expected=2)["mode"] == "review",
        role["possible_answers"] == [[25, 1]] and role["required"] == 1,
        invoke("roles", ["derive"], read_event(role, [31, 1]))["survivors"] == [1],
        invoke("roles", ["derive"], read_event(role, [29, 1]))["mode"] == "review",
        invoke("roles", ["derive"], lambda r: r.update(objective="answer"))["mode"]
        == "inactive",
        equations["required"] == 2 and equations["probe"] == 0,
        invoke("derive", ["derive"], read_event(equations, [6, 1]))["probe"] == 1,
        invoke("derive", ["derive"], read_event(equations, [5, 1]))["spent"] == 1,
        invoke("derive", ["derive"], lambda r: r.update(budget=1))["mode"]
        == "unresolved",
        invoke(
            "derive",
            ["derive"],
            lambda r: r.update(hypotheses=["A", "A**100"]),
            expected=2,
        )["mode"]
        == "review",
        invoke("pool", ["pool"], lambda req: req.update(observation=None), expected=2)[
            "mode"
        ]
        == "review",
        invoke("place", ["place"], lambda req: req.update(reviews=None), expected=2)[
            "mode"
        ]
        == "review",
        pooled["probe"] == 1 and pooled["value"] == [319, 50],
        pooled["replanned_value"] == pooled["value"],
        invoke("pool", ["pool"], observe(pooled, 1))["action"] == [1],
        invoke("pool", ["pool"], observe(pooled, 0))["mode"] == "inactive",
        invoke("pool", ["pool"], observe(pooled, 0, pin="bad"), expected=2)["mode"]
        == "review",
        committed["probe"] == 0 and committed["replanned_value"] == [291, 50],
        invoke("pool", ["pool"], observe(committed, 0))["action"] is None,
        invoke("pool", ["pool"], lambda r: r.update(budget=0))["mode"] == "inactive",
        views["original"]["pin"] != views["swapped"]["pin"],
        invoke("place", ["place"], paired("R 101010", "R 010101"))["check_first"]
        == [3, 5],
        invoke("place", ["place"], paired("R 111111", "R 111111"))["check_first"] == [],
        invoke("place", ["place"], paired("R 000000", "R 111111"))["mode"]
        == "inactive",
        invoke("place", ["place"], paired("P 01", "R 111111"), expected=2)["mode"]
        == "review",
        trial["mode"] == "experiment" and trial["action"] == "010",
        trial["cost"] == 3 and trial["price"] == 2 and trial["probes"] == 1,
        trial["forecast"] == {"compact": 0, "expanded": 1},
        trial["immediate_cost"] == 7,
        zero["mode"] == "decide" and zero["action"] == "100",
        one["mode"] == "decide" and one["action"] == "010",
        zero["spent"] == one["spent"] == 2 and zero["remaining"] == 2,
        replay_config(0, "expired")["mode"] == "review",
        invoke("configure", ["configure"], lambda x: x.update(budget=2))["shortfall"]
        == 1,
        better["improved_tie"] and better["plan"] == [1],
        better["benefits"] == [10, 10] and better["fee"] == 1,
        rehearsal["test_rule"] is None and rehearsal["identical_final_rule"],
        priced["mode"] == "clarify" and priced["inquiry"]["worst"] == "12",
        priced["fixed"]["name"] == "Targeted" and priced["fixed"]["worst"] == "42",
        priced["regret_reduction"] == "30",
        example("price", lambda r: r.update(ask=None))["selected"] == "Targeted",
        example("price", lambda r: r.update(cap=1))["mode"] == "unresolved",
        example("price", lambda r: r.update(interval=[6, 6]))["selected"] == "Targeted",
        example("price", lambda r: r.update(interval=[10, 0]), 2)["mode"] == "review",
        schedule["maxima"] == [10, 10] and schedule["benefits"] == [9, 9],
        schedule["plan"] == [2, 3] and schedule["fee"] == 3,
        schedule["reason"] == "joint_search" and schedule["losses"] == [1, 1],
        strict["mode"] == "clarify" and strict["second_gap"] == 10,
        example("schedule", lambda r: r.update(contract="objective"))["mode"]
        == "clarify",
        example("schedule", lambda r: r.update(objective="access"))["plan"] == [0],
        example("schedule", lambda r: r.update(objective="surplus"))["plan"] == [1],
        invoke(
            "schedule",
            ["schedule"],
            lambda r: r.update(tolerance=[True, 1]),
            expected=2,
        )["mode"]
        == "review",
        rehearsal["mode"] == "inactive" and rehearsal["scope"] == "simulation",
        rehearsal["procedure_totals"]["advisor"]["after_setup"] == 13,
        rehearsal["procedure_totals"]["empirical"]["after_setup"] == 24,
        rehearsal["procedure_totals"]["always"]["after_setup"] == 21,
        invoke(
            "rehearse", ["rehearse"], lambda r: r.update(scope="operator"), expected=2
        )["mode"]
        == "review",
        invoke(
            "rehearse",
            ["rehearse"],
            lambda r: r["records"][1].update(unit="N1"),
            expected=2,
        )["mode"]
        == "review",
        joint["alternatives"][0]["expected_net"] == 75 and joint["fee"] == 2,
        readback("joint", joint, test=0, reading=0)["action"] == "Standard",
        readback("joint", joint, test=0, reading=1)["mode"] == "clarify",
        example("joint", lambda c: c.update(contract="first"))["mode"] == "clarify",
        example("joint", lambda c: c.update(budget=2, require_resolution=True))["mode"]
        == "unresolved",
        example("joint", lambda c: c.update(max_facts=6), 2)["mode"] == "review",
        route["mode"] == "interpret",
        example("route", lambda c: c.update(reply="time", plan_pin=route["plan_pin"]))[
            "proposed_objective"
        ]
        == "time",
        signal["probe"] == "00" and signal["forecast"] == "10",
        readback("signal", signal, probe="00", reading=1)["controller"] == "A",
        example("signal", lambda c: c.update(objective="time"))["probe"] == "1",
        example("signal", lambda c: c.pop("objective"))["mode"] == "clarify",
        robust["root_plan"]["exact"] == "81161/1450",
        robust["immediate"]["minimum_represented_net"] == 21,
        readback("omitted", robust, probe=2, reading=0)["probe"] == 0,
        readback("omitted", robust, probe=2, reading=1)["probe"] == 1,
        readback("witness", witness, probe=witness["probe"], left="AA", right="A")[
            "witness"
        ]
        == witness["probe"],
        readback("witness", witness, probe=witness["probe"], left="AA", right="AA")[
            "probe"
        ]
        != witness["probe"],
        "interpretation_hint" not in invoke("maintenance", ["maintenance"]),
        charges["check"]["agree"] == 2 and charges["check"]["disagree"] == 6,
        abs(charges["check"]["expected"] - 2.64) < 1e-8,
        withheld["mode"] == "unresolved" and withheld["answer"] is None,
        "/" in withheld["omission_check"]["compatible_escapes"],
        demo["predicted_outcomes"] == 144 and len(demo["probe"]) == 31,
        replay_csv(row)["answer"] == sample,
        replay_csv(["unexpected"])["mode"] == "review",
        invoke("dialect", ["dialect"], lambda r: r.update(escapes=",!"), expected=2)[
            "mode"
        ]
        == "review",
        start["action"] == "X" and start["price"] == 2,
        invoke("maintenance", ["maintenance"], finish)["action"] == "P",
        invoke("maintenance", ["maintenance"], switch, expected=2)["mode"] == "review",
        invoke("maintenance", ["maintenance"], lambda r: r.pop("objective"))["mode"]
        == "clarify",
        invoke("stream", ["stream"])["action"] == "check",
        invoke("stream", ["stream"], lambda r: r.update(hazard=50))["action"] == "keep",
        invoke(
            "stream",
            ["stream"],
            lambda r: r.update(
                history=[dict(choice="check", signal="agree", source="public")]
            ),
        )["action"]
        == "inspect",
        invoke("horizon", ["horizon"])["net_fraction"] == "71/5",
        invoke(
            "horizon",
            ["horizon"],
            lambda x: x.update(
                history=[dict(choice="sample", signal="yes", source="demo")]
            ),
        )["choice"]
        == "reroute",
        invoke(
            "horizon",
            ["horizon"],
            lambda x: x.update(
                history=[dict(choice="sample", signal="no", source="demo")]
            ),
        )["mode"]
        == "inactive",
        invoke("omission", ["omission"], lambda x: x["batches"][0].pop("false_alarm"))[
            "mode"
        ]
        == "review",
        invoke("clauses", ["clauses"])["review_indices"] == [3],
        invoke("clauses", ["clauses"], lambda x: x.update(replies=["R2"]))["results"][
            3
        ]["leaders"]
        == ["B"],
        invoke("clauses", ["clauses"], lambda x: x.update(replies=["M1"]))["results"][
            3
        ]["mode"]
        == "clarify",
        invoke("omission", ["omission"])["probe"] == "case",
        invoke("omission", ["omission"], lambda x: x.update(budget=0))["mode"]
        == "no_extra_test",
        invoke("omission", ["omission"], lambda x: x.update(budget=-1), expected=2)[
            "mode"
        ]
        == "review",
        invoke("adapter", ["adapter"])["mode"] == "experiment",
        invoke("adapter", ["adapter"], lambda x: x.update(plan_pin="0" * 64))["reason"]
        == "plan_changed",
        invoke("reach", ["reach"])["unreachable_classes"] == ["premium"],
        invoke("reach", ["reach"], lambda x: x["case"].update(budget=0.14))[
            "unreachable_classes"
        ]
        == [],
        [r["leaders"] for r in metrics["results"]] == [["B"], ["C"], []],
        metrics["results"][2]["mode"] == "clarify",
        local["proposals"] == ["B"] and local["review_items"] == ["tomorrow"],
        invoke("scope", ["scope"], lambda x: x.update(contract="intent"))["mode"]
        == "clarify",
        plan["worst_additional_charge"] == 6 and plan["policy"]["1"]["probe"] == 2,
        fast["policy"] == plan["policy"] and fast["states_searched"] == 0,
        invoke("robust", ["robust"], lambda x: x["case"].update(budget=5))["mode"]
        == "unresolved",
        invoke(
            "robust",
            ["robust"],
            lambda x: x.update(
                observations=[
                    dict(probe=0, source="bench", value="1"),
                    dict(probe=2, source="field", value="1"),
                ]
            ),
        )["policy"]
        == {"decision": "rework"},
        first["probe"] == "trace",
        second["mode"] == "decide",
        second["decision"] == "restart_cache",
        invoke("dispatch", change=invalid, expected=2)["mode"] == "review",
        invoke("brief", ["frame"])["mode"] == "reframe",
        invoke("discover", ["discover"])["mode"] == "experiment",
        selected["advice"] == "Z",
        submitted["advice"] == "A" and submitted["spent"] == 3,
        conflict["advice"] == "D" and not conflict["matching"],
        invoke("acceptance", ["acceptance"])["probe"] == "inspect",
        forecast["forecast_action"] == "reprint" and forecast["decision"] is None,
        portfolio["selection"]["projects"] == ["A", "C", "D"],
        portfolio["single_change"]["B"]["opportunity_cost"] == 3,
        invoke("portfolio", ["portfolio"], lambda r: r.update(frame="Q"))["mode"]
        == "clarify",
        invoke("clarify", ["clarify"])["probe"] == "objective",
        invoke("response", ["response"])["action"]["probe"] == [1, 8],
        response["action"]["predictions"]
        == [1 + t + 2 * x * min(t, 3) for x in range(9) for t in range(9)],
        len(observations) == 2 and mend["spent"] == 6,
        all(
            calculate(tree, x, y) == max(x, y)
            for x in range(-20, 21)
            for y in range(-20, 21)
        ),
        invoke(
            "mend", ["mend"], lambda r: r["case"].update(current="open(x)"), expected=2
        )["mode"]
        == "review",
    ]
    failed = [i for i, ok in enumerate(checks, 1) if not ok]
    if failed:
        raise ValueError("example behavior changed at checks", failed)
    print(f"{len(checks)} local behavior checks passed.")


if __name__ == "__main__":
    main()
