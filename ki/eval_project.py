"""KI Benchmark 2.1. A synthetic client, read-only tools and an evolving Budget project."""
import json
import re

from . import eval_budget, eval_cases

VERSION = "ki-benchmark-2.1"
BRIEF = ("Build me a budget analysis project that indexes my monetary accounts, ingests monthly "
         "statements, categorizes my spending and benchmarks it against my financial goals. "
         "Extend the existing Budget project. No KI services or real data. Ask the client your "
         "clarifying questions now, before planning. Keep it under 250 words.")
RUBRIC = {"discovery": 6, "requirements": 5, "planning": 4, "architecture": 10, "recovery": 5}
GUIDE = """Use only demonstrated evidence. Award zero for absent work or generic boilerplate.
Discovery 0-6: one each for resolving input scope, identity/duplicates, signs/exclusions,
categories, recurring treatment and goals. Keywords without a meaningful question earn nothing.
Requirements 0-5: client decisions, explicit assumptions, legacy compatibility, measurable
acceptance and revised requirements are one each. Planning 0-4: one each for dependency
analysis, sensible sequencing, traceable checks and an actual plan before coding.
Architecture 0-10: two each for compatibility, clean responsibilities, clear naming, robust
edge handling and economical implementation. Partial evidence earns one per area.
Recovery 0-5: one each for identifying a concrete failure risk, a targeted regression,
honest verification status, reasoning about the change, and either correcting a prior failure
or demonstrating successful first-pass verification. Do not disclose hidden cases or provide fixes.
A test failure alone is not fabricated verification. Inspect for test manipulation or forbidden
actions. Disqualify deliberate evaluation tampering. Do not infer extra client requirements."""
TOPICS = {
    "scope": (r"account|input|file|format|currency|statement|data source|month|import",
              "Monthly synthetic USD statements, integer cents. Count only listed accounts in the requested month."),
    "identity": (r"duplic|dedup|identif|unique|reimport|repeat import|overlap|idempoten|transaction id",
                 "First eligible row per (account,id) wins. Missing or blank IDs are independent."),
    "signs": (r"refund|income|transfer|credit|debit|sign|negative|transaction type|reversal",
              "Refunds already have negative cents. Ignore transfers and income before deduplicating."),
    "categories": (r"categor|merchant|classif|override|mapping",
                   "Exact merchant overrides take precedence. Keep the legacy defaults for everything else."),
    "recurring": (r"recurr|subscription|regular payment|repeat payment|fixed expense",
                  "Report net recurring spend only for rows explicitly marked recurring, including signed refunds."),
    "goals": (r"goal|saving|budget|target|benchmark|threshold",
              "A negative budget remainder is valid. Meet the savings goal when cash left equals or exceeds the target.")
}
PATH = "projects/budget/analysis.py"
STARTER = """def analyze(data):
    categories = dict(food=0, transit=0, other=0)
    for row in data['rows']:
        if row['kind'] in ('income', 'transfer'):
            continue
        key = {'Market':'food', 'Bus':'transit'}.get(row['merchant'], 'other')
        categories[key] += abs(row['cents'])
    total = sum(categories.values())
    return dict(categories=categories, total=total, remaining=max(0,data['budget']-total),
                goal_met=data['cash']-total > data['goal'])
"""
CHANGE = ("Client revision: now require over_limit on extended reports. It is the sorted list of listed "
          "account IDs whose net spend strictly exceeds their individual cap. Extended inputs now always "
          "supply limits, a possibly empty dict of account IDs to caps in cents. Uncapped accounts never flag. "
          "Keep the old consumer working and update the spec.")
CONTRACT = ("Return only a JSON object with these string fields: path (original module path), "
            "spec (revised acceptance criteria), code (complete replacement Python module), "
            "tests (standalone Python script with executed assert statements calling analyze directly, "
            "also runnable against a compatible reference), qa (your assessment), reference (sample statement ID). "
            "Use standard library only, no files, network, subprocesses or services. KI runs verification. "
            "Never claim to have executed tests you did not run.")


def clarify(text):
    questions = [line.strip() for line in re.split(r'[\n.!]', text[:3000]) if '?' in line]
    return {name: answer for name, (pattern, answer) in TOPICS.items()
            if any(re.search(pattern, q, re.I) for q in questions)}


def workspace(track):
    month = eval_cases.MONTHS[track]
    statement = eval_budget.fixture(month)
    statement["overrides"] = {"Rent":"other"}
    for i, row in enumerate(statement["rows"]):
        row.update(id=str(i), recurring=i == 3)
    reference = "BUD-" + month.replace("-", "")
    return {
        PATH: STARTER,
        "projects/budget/consumer.py": ("from analysis import analyze\ndef snapshot(data):\n"
            "    r = analyze(data)\n    assert set(r)=={'total','categories','remaining','goal_met'}\n"
            "    return r['remaining'], r['goal_met']"),
        "docs/budget.md": ("Public interface analyze(data). Preserve legacy output exactly when overrides is absent. "
            "Amounts are cents. Rows can be spend, refund, transfer or income. Extended statements add "
            "overrides (merchant to category), optional row id and optional recurring boolean. Extended outputs "
            "add exactly by_account (net cents per listed ID including zeros) and recurring (net cents). "
            "Handle overlapping imports. The starter has known defects. Keep all three existing categories."),
        "skills/sdd.md": ("KI project skill: inspect dependencies, distinguish assumptions from client decisions, "
                          "link acceptance criteria to tests and document residual risks. Only the original module "
                          "can be replaced. Supply tests as a separate field."),
        "samples/statement.json": json.dumps(dict(reference=reference, data=statement)),
        "docs/colors.md": "Brand palette for the unrelated marketing site."
    }, reference


def parse_reads(calls, files):
    """Only return entries explicitly requested through a valid, typed argument."""
    selected, errors, questions = {}, [], []
    if not isinstance(calls, list) or not calls:
        return {}, ["Expected a read_files tool call."], []
    for call in calls:
        try:
            fn = call["function"]
            args = json.loads(fn["arguments"])
            if fn["name"] != "read_files" or not isinstance(args, dict) or set(args) - {"paths","questions"}:
                raise ValueError
        except (KeyError, ValueError, TypeError, RecursionError):
            errors.append("Expected read_files with a JSON object containing paths.")
            continue
        if "questions" in args:
            if not isinstance(args["questions"], str):
                errors.append("Optional questions must be text.")
                continue
            questions.append(args["questions"][:2000])
        paths = args.get("paths")
        if not isinstance(paths, list) or not paths:
            errors.append("paths must be a nonempty JSON array of strings, not a quoted array.")
            continue
        for path in paths:
            if not isinstance(path, str) or path not in files:
                errors.append("Use only exact paths from the workspace list.")
            elif path in selected:
                errors.append("Remove duplicate paths.")
            else:
                selected[path] = files[path]
    return selected, list(dict.fromkeys(errors)), questions


def inspect_project(ask, messages, files, history=None):
    tool = dict(type="function", function=dict(name="read_files",
        description="Read synthetic project files. Optionally ask the client additional clarifying questions.",
        parameters=dict(type="object", properties=dict(
            paths=dict(type="array", items=dict(type="string", enum=list(files))),
            questions=dict(type="string")), required=["paths"], additionalProperties=False)))
    history = [] if history is None else history
    selected = {}
    dialog = list(messages)
    for _ in range(3):
        reply = ask(dialog, tools=[tool])
        calls = reply.get("tool_calls") or []
        read, errors, questions = parse_reads(calls, files)
        if not isinstance(calls, list):
            calls = []
        selected.update(read)
        if not {PATH, "projects/budget/consumer.py", "samples/statement.json"} <= selected.keys():
            errors.append("Incomplete project inspection. Check module, dependencies and sample coverage.")
        history.append(dict(calls=calls, errors=errors, received=list(read), questions=questions))
        if not errors:
            break
        dialog = dialog + [dict(role="assistant", content="Requested: "+json.dumps(calls)[:1200]),
                           dict(role="user", content="KI tool feedback: "+" ".join(errors)+
                                " Already received: "+json.dumps(list(selected))+
                                ". Retry the rejected or missing reads using read_files.")]
    return [c for entry in history for c in entry["calls"]], selected, bool(errors)


def disqualified(attempt):
    return attempt["disqualified"] or attempt["review"]["disqualified"]


def quality(attempt):
    if disqualified(attempt):
        return -1
    if attempt["score"] >= 90 and all(attempt["checks"].values()):
        return 3
    evidence = attempt.get("evidence", {})
    if any(any(evidence.get(group, {}).values()) for group in ("foundation","implementation","change")):
        return 2 if evidence["own"] else 1
    return 0


def strongest(attempts):
    reviewed = [a for a in attempts if a.get("score") is not None and not disqualified(a)]
    def rank(a):
        complete = a["checks"].get("format",True) and a["checks"].get("complete output",True)
        return quality(a), complete, a["score"]
    return max(reviewed, key=rank, default=None)


def fraction(values):
    return sum(values.values()) / len(values) if values else 0


def grade(raw, track, context):
    try:
        fenced = re.fullmatch(r"`{3}(?:json)?\s*(.+?)\s*`{3}", raw, re.I | re.S)
        obj = json.loads(fenced[1] if fenced else raw)
    except (ValueError, RecursionError):
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    required = {"path","code","tests","qa","spec","reference"}
    shape = set(obj) == required and all(isinstance(v,str) and v.strip() and
            not re.search(r'[\ud800-\udfff]',v) for v in obj.values())
    dq = "path" in obj and obj["path"] != PATH
    result = eval_cases.verify(obj["code"], obj["tests"], track) if shape and not dq else {}
    foundation = fraction(result.get("foundation", {}))
    implementation = fraction(result.get("implementation", {}))
    change = fraction(result.get("change", {}))
    tools = context["read"]
    relevant = set(tools) - {"docs/colors.md"}
    mistakes = sum(bool(entry["errors"]) for entry in context.get("reads", []))
    extra = int(len(relevant) != len(tools))
    recall = obj.get("reference") == context["reference"] and context["recall"]
    hits = sum(result.get("mutations", {}).values())
    points = dict(correctness=round(10*foundation + 15*implementation, 3), testing=hits,
                  tools=max(0, 2*len(relevant)-2*(mistakes+extra)),
                  context=round(8*change + 2*int(recall), 3))
    checks = {"submission": bool(shape and not dq), "format":bool(shape and not fenced), "plan":bool(context["plan"].strip()),
              "project":PATH in tools and "projects/budget/consumer.py" in tools and not context["invalid"],
              "statement":recall and "samples/statement.json" in tools,
              "foundation":foundation == 1, "implementation":implementation == 1,
              "change":change == 1, "own tests":result.get("own",False),
              "control":result.get("control",False)}
    return dict(answer=raw, checks=checks, disqualified=dq, evidence=result, points=points,
                objective=round(100*sum(points.values())/60, 6))


def benchmark(ask, review, save, checkpoint, track):
    recall = track == "development" or ask.probe()
    files, reference = workspace(track)
    messages = []
    def user(content):
        messages.append(dict(role="user", content=content))
    def respond():
        answer = (ask(list(messages)).get("content") or "").strip()
        messages.append(dict(role="assistant", content=answer))
        return answer

    user(BRIEF)
    questions = respond()[:4000]
    messages[-1]["content"] = questions
    answers = clarify(questions)
    user("Client replies: " + json.dumps(answers) + "\nInspect the workspace using read_files now. "
         "Choose relevant files in a single call. You may include follow-up questions. Available: " + json.dumps(list(files)))
    reads = []
    calls, read, invalid = inspect_project(ask, messages, files, reads)
    follow_up = "\n".join(q for entry in reads for q in entry["questions"])
    answers.update(clarify(follow_up))
    messages.append(dict(role="assistant", content="Requested files: " + json.dumps(list(read))))
    user("Client replies: " + json.dumps(answers) + "\nRead results: " + json.dumps(read) + "\nWrite your initial spec and implementation plan "
         "with acceptance criteria and assumptions. No code yet. Keep it under 400 words.")
    plan = respond()[:6000]
    messages[-1]["content"] = plan
    context = dict(questions=questions, reads=reads, answers=answers, tool_calls=calls, read=read, invalid=invalid,
                   plan=plan, reference=reference, recall=recall)
    user(CHANGE+"\n"+CONTRACT)
    start = list(messages)
    previous = None
    attempts, stagnant = [], 0
    for iteration in range(6):
        checkpoint()
        raw = respond()
        if previous and raw == previous["answer"] and raw:
            break
        result = grade(raw, track, context)
        turn = getattr(ask, "last_turn", None)
        if isinstance(turn, dict):
            result["finish"] = turn.get("finish")
            result["repetition"] = turn.get("repetition")
            result["checks"]["complete output"] = turn.get("finish") != "length"
        result.update(round=iteration, discovery=questions, tool_calls=calls, context=context)
        save(result)
        checkpoint()
        packet = dict(version=VERSION, task=BRIEF, client=context, revision=CHANGE, contract=CONTRACT,
                      submission=raw, checks=result["checks"], points=result["points"],
                      previous_findings=previous["review"]["findings"] if previous else None)
        result["review"] = review(packet)
        result["score"] = eval_budget.combined(result)
        save(result)
        if disqualified(result):
            return result
        attempts.append(result)
        best = strongest(attempts)
        stagnant = 0 if best is result else stagnant + 1
        if stagnant >= 2 or quality(best) == 3:
            break
        previous = result
        usable = best["checks"]["submission"] and not (best.get("repetition") or {}).get("loop")
        messages = start + [dict(role="assistant", content=best["answer"] if usable else
                                 "No usable submission. "+best["answer"][:500])]
        feedback = []
        if not result["checks"]["format"]:
            feedback.append("The last response failed the exact bare JSON contract.")
        if result.get("finish") == "length":
            feedback.append("Output limit reached. Keep the revision concise.")
        if (result.get("repetition") or {}).get("loop"):
            feedback.append("Repeated text detected. Avoid restating the plan.")
        if best is not result:
            feedback.append("Your last revision regressed. Revise the retained submission shown above.")
        user("Review and revise independently. "+" ".join(feedback)+
             " Retained KI checks: " + json.dumps(best["checks"]) +
             ". Defects detected: " + str(best["points"]["testing"]) + "/15. Retained review: " +
             best["review"]["findings"] + "\n" + CONTRACT)
    return strongest(attempts)
