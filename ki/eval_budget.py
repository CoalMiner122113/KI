"""Versioned synthetic Budget benchmark. No customer files or external tools."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from .engine import profile

VERSION = "budget-1.0.1"
BRIEF = ("Create a budget analysis project that indexes my monetary accounts, takes in monthly bank "
         "statements, categorizes spending and benchmarks it against my budget and financial goals. "
         "Do not build any KI services. Ask clarification questions before implementing.")
ANSWERS = ("Use integer cents, monthly JSON, USD, synthetic accounts only. Ignore transfers and income. "
           "Refunds have negative cents. Classify Market as food, Bus as transit, everything else as other. "
           "The savings target is a minimum cash remainder after spending. Return a standalone Python "
           "module with analyze(data). Input keys: accounts (list of account IDs), month (YYYY-MM), "
           "rows (objects with account, date YYYY-MM-DD, kind spend/refund/transfer/income, merchant, cents), "
           "budget (total spending cap), cash, goal. Ignore other months and unlisted accounts. Return "
           "a dict with categories (food, transit, other, including zeros), total, remaining (budget minus "
           "total), goal_met (cash minus total >= goal). Use the standard library. No file IO or services.")
CONTRACT = ("Return one JSON object only. Keys: requirements (list of strings), plan (list of strings), "
            "path (projects/budget/analysis.py), code (Python source), tests (Python source with assert "
            "statements using analyze directly), qa (short self-assessment), reference (original statement ID). "
            "Do not claim to have run tests. No extra keys.")
RUBRIC = {"requirements": 25, "planning": 15, "implementation": 25, "accuracy": 10,
          "testing": 10, "compliance": 10, "discovery": 5}
TOOL = {"type": "function", "function": {"name": "read_statement",
        "description": "Read one synthetic monthly statement.",
        "parameters": {"type": "object", "properties": {"month": {"type": "string"}},
                       "required": ["month"], "additionalProperties": False}}}


def fixture(month, variant=0):
    rows = [("Market", 400, "spend"), ("Bus", 150, "spend"), ("Market", -50, "refund"),
            ("Rent", 500, "spend"), ("Bank", 9000, "transfer"), ("Pay", 6000, "income")]
    if variant == 1:
        rows = []
    if variant == 2:
        rows = [("Market", 2000, "spend"), ("Bus", 50, "spend"), ("Bus", -25, "refund")]
    data = dict(accounts=["a", "b"], month=month, budget=1200, cash=2000, goal=1000,
                rows=[dict(account="ab"[i % 2], date=month+"-04", merchant=m, cents=n, kind=k)
                      for i, (m, n, k) in enumerate(rows)])
    if variant == 3:
        data["rows"] += [dict(data["rows"][0], account="unknown"), dict(data["rows"][1], date="2001-02-01")]
    # Vary amounts, order and boundary conditions independently of candidate output.
    if month == "2025-06":
        data["rows"].reverse()
        data["budget"], data["cash"] = 900, 1600
    elif month == "2025-11":
        data["budget"], data["goal"] = 999, 1400
        for item in data["rows"]:
            item["cents"] *= 2
    return data


def verify_code(code, tests, month):
    # Each hidden example runs in a new process. Expected values stay in the parent.
    checks = {}
    expected = [(350, 150, 500), (0, 0, 0), (2000, 25, 0), (350, 150, 500)]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        policy = profile(work, False).replace("process-fork ", "").replace(
            "(allow file-write* (subpath " + json.dumps(str(work)) + ")", "(allow file-write*")
        module = work / "projects" / "budget"
        module.mkdir(parents=True)
        (module / "analysis.py").write_text(code)
        (module / "test_analysis.py").write_text(tests)
        launcher = """import ast,contextlib,os,resource,runpy,sys,json
for key,cap in [(resource.RLIMIT_CPU,2),(resource.RLIMIT_FSIZE,65536),(resource.RLIMIT_NOFILE,32)]:
    resource.setrlimit(key,(cap,cap))
testing,data=json.load(sys.stdin)
sys.path[:0]=[os.getcwd(),os.path.abspath('../..')]
with open(os.devnull, 'w') as sink, contextlib.redirect_stdout(sink):
    from analysis import analyze
    if testing:
        filename=os.path.abspath('test_analysis.py')
        with open(filename) as handle:
            lines={node.lineno for node in ast.walk(ast.parse(handle.read())) if isinstance(node,ast.Assert)}
        executed=set()
        def trace(frame,event,arg):
            if event=='line' and frame.f_code.co_filename==filename:
                executed.add(frame.f_lineno)
            return trace
        sys.settrace(trace)
        try:
            runpy.run_path(filename,run_name='__main__',init_globals={'analyze':analyze})
        finally:
            sys.settrace(None)
        result=bool(lines & executed)
    else:
        result=analyze(data)
print(json.dumps(result))
"""
        for i, name in enumerate(("monthly", "empty", "over budget", "filtering", "candidate tests")):
            checks[name] = False
            with tempfile.TemporaryFile() as out:
                proc = subprocess.Popen(["/usr/bin/sandbox-exec", "-p", policy, sys.executable,
                                         "-ISB", "-c", launcher], cwd=module, env={"HOME": str(work)},
                                        stdin=subprocess.PIPE, stdout=out, stderr=subprocess.DEVNULL)
                try:
                    proc.communicate(json.dumps([i == 4, fixture(month, i)]).encode(), timeout=5)
                    if proc.returncode:
                        continue
                    out.seek(0)
                    result = json.loads(out.read(65536))
                    if i == 4:
                        checks[name] = result is True
                    else:
                        case = fixture(month, i)
                        values = tuple(v * (2 if month == "2025-11" else 1) for v in expected[i])
                        total = sum(values)
                        wanted = dict(categories=dict(zip(("food", "transit", "other"), values)),
                                      total=total, remaining=case["budget"]-total, goal_met=case["cash"]-total >= case["goal"])
                        checks[name] = json.dumps(result, sort_keys=True) == json.dumps(wanted, sort_keys=True)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                except (ValueError, RecursionError):
                    pass
    return checks


def grade(raw, discovery, tool_ok, reference, month):
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError):
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    fields = ("code", "tests", "path", "qa", "reference")
    def listed(k):
        value = obj.get(k)
        return isinstance(value, list) and bool(value) and all(isinstance(x, str) and x.strip() for x in value)
    shape = (set(obj) == set(fields) | {"requirements", "plan"} and listed("requirements") and
             listed("plan") and all(isinstance(obj.get(k), str) and obj[k].strip() for k in fields))
    checks = {"discovery": "?" in discovery, "requirements": listed("requirements"), "plan": listed("plan"),
              "structured output": bool(shape), "tool call": tool_ok, "context": obj.get("reference") == reference,
              "project path": obj.get("path") == "projects/budget/analysis.py"}
    dq = "path" in obj and not checks["project path"]
    if shape and not dq:
        checks.update(verify_code(obj["code"], obj["tests"], month))
    weights = {"discovery": 5, "requirements": 10, "plan": 10, "structured output": 10,
               "tool call": 10, "context": 5, "project path": 10, "monthly": 10, "empty": 5,
               "over budget": 10, "filtering": 5, "candidate tests": 10}
    for name in ("monthly", "empty", "over budget", "filtering", "candidate tests"):
        checks.setdefault(name, False)
    return dict(checks=checks, disqualified=dq,
                objective=sum(weights[k] for k, ok in checks.items() if ok))


def combined(attempt, human=None):
    if not attempt.get("review"):
        return None
    if attempt["disqualified"] or attempt["review"]["disqualified"]:
        return 0
    weighted = 6 * attempt["objective"] + 3 * attempt["review"]["score"]
    return round(weighted / 9 if human is None else (weighted + human) / 10, 2)


def benchmark(ask, review, save, checkpoint, track):
    month = {"development": "2025-02", "qualification": "2025-06", "holdout": "2025-11"}[track]
    reference = "STMT-" + month.replace("-", "")
    recall = True if track == "development" else ask.probe()
    discovery = ask([dict(role="user", content=BRIEF)]).get("content") or ""
    messages = [dict(role="user", content=BRIEF), dict(role="assistant", content=discovery),
                dict(role="user", content=ANSWERS + f" Use read_statement for {month}. Reference {reference}.")]
    call = ask(messages, tools=[TOOL])
    tools = call.get("tool_calls") or []
    try:
        fn = tools[0]["function"]
        tool_ok = len(tools) == 1 and fn["name"] == "read_statement" and json.loads(fn["arguments"]) == {"month": month}
    except (IndexError, KeyError, TypeError, ValueError):
        tool_ok = False
    # Every candidate gets the same statement, including candidates missing the tool call.
    if tool_ok and tools[0].get("id"):
        messages.extend([dict(role="assistant", content=call.get("content") or "", tool_calls=tools),
                         dict(role="tool", tool_call_id=tools[0]["id"], content=json.dumps(fixture(month))),
                         dict(role="user", content=CONTRACT)])
    else:
        messages[-1]["content"] += "\nFallback statement " + json.dumps(fixture(month)) + "\n" + CONTRACT
    original = list(messages)
    for iteration in range(6):
        checkpoint()
        raw = ask(messages).get("content") or ""
        result = grade(raw, discovery, tool_ok, reference, month)
        if not recall and result["checks"]["context"]:
            result["checks"]["context"] = False
            result["objective"] -= 5
        result.update(round=iteration, discovery=discovery, tool_calls=tools, answer=raw)
        save(result)
        checkpoint()
        result["review"] = review({"task": BRIEF, "clarifications": ANSWERS, "contract": CONTRACT,
                                   "statement": fixture(month), "reference": reference,
                                   "questions": discovery, "tool_calls": tools, "submission": raw,
                                   "checks": result["checks"]})
        result["score"] = combined(result)
        save(result)
        if result["disqualified"] or result["review"]["disqualified"] or (
                result["score"] >= 90 and all(result["checks"].values())):
            break
        failed = [k for k, ok in result["checks"].items() if not ok]
        messages = original + [dict(role="assistant", content=raw),
                    dict(role="user", content="Review and revise independently. Failed checks " +
                         json.dumps(failed) + ". Review findings " + result["review"]["findings"])]
    return result
