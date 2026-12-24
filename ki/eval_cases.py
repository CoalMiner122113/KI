"""Private Budget 2.0 cases. Only the input of a single check enters each sandbox."""
import inspect
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from . import eval_budget
from .engine import profile

MONTHS = {"development": "2025-02", "qualification": "2025-06", "holdout": "2025-11"}

# Reference and single-fault variants are only imported by the submitted test script.
def analyze(data):
    categories = dict(food=0, transit=0, other=0)
    accounts = dict.fromkeys(data['accounts'], 0)
    recurring = 0
    seen = set()
    for row in data['rows']:
        account = row['account']
        if account not in accounts: continue
        if row['date'][:7] != data['month']: continue
        if row['kind'] in ('transfer', 'income'): continue
        key = (account, row.get('id'))
        if key[1] and key in seen: continue
        seen.add(key)
        merchant = row['merchant']
        default = {'Market':'food','Bus':'transit'}.get(merchant, 'other')
        category = data.get('overrides', {}).get(merchant, default)
        value = row['cents']
        categories[category] += value
        accounts[account] = accounts.get(account, 0) + value
        if row.get('recurring'): recurring += value
    total = sum(categories.values())
    result = dict(categories=categories, total=total, remaining=data['budget']-total,
                  goal_met=data['cash']-total >= data['goal'])
    if 'overrides' in data:
        result.update(by_account=accounts, recurring=recurring,
                      over_limit=sorted(k for k,v in accounts.items() if k in data['limits'] and v > data['limits'][k]))
    return result


CONTROL = inspect.getsource(analyze)
FAULTS = {
    "account": ("account not in accounts", "False"),
    "month": ("row['date'][:7] != data['month']", "False"),
    "transfer": ("('transfer', 'income')", "('income',)"),
    "income": ("('transfer', 'income')", "('transfer',)"),
    "refund": ("value = row['cents']", "value = abs(row['cents'])"),
    "overdrawn": ("data['budget']-total", "max(0,data['budget']-total)"),
    "goal boundary": (">= data['goal']", "> data['goal']"),
    "empty": ("categories=categories", "categories=categories if data['rows'] else {}"),
    "merchant": ("merchant = row['merchant']", "merchant = row['merchant'].title()"),
    "duplicate": ("key in seen", "False"),
    "identity": ("(account, row.get('id'))", "(None, row.get('id'))"),
    "override": ("data.get('overrides', {})", "{}"),
    "recurring": ("if row.get('recurring')", "if False"),
    "limit boundary": ("v > data['limits']", "v >= data['limits']"),
    "idle account": ("by_account=accounts", "by_account={k:v for k,v in accounts.items() if v}"),
}


def mutants():
    for name, (old, new) in FAULTS.items():
        if CONTROL.count(old) != 1:
            raise ValueError("Invalid mutation " + name)
        yield name, CONTROL.replace(old, new)


def cases(track):
    month = MONTHS[track]
    for number, label in enumerate(("monthly", "empty", "overspend", "filtering")):
        yield "foundation", label, eval_budget.fixture(month, number)
    amount, merchant = {"development": (325, "Rail"), "qualification": (991, "Cafe"),
                        "holdout": (1723, "Water")}[track]
    def row(account="x", name="Market", value=amount, uid="n1", recurring=False):
        return dict(account=account, merchant=name, cents=value, id=uid, recurring=recurring,
                    date=month+"-17", kind="refund" if value < 0 else "spend")

    def example(*rows, **options):
        return {**dict(accounts=["z", "x", "y"], month=month, rows=list(rows),
                       budget=amount-1, cash=amount+400, goal=400, limits={}, overrides={}), **options}

    a, b = row(), row("z", merchant, amount+2, recurring=True)
    refund = row("x", merchant, -amount-1, "reverse", True)
    yield "implementation", "duplicate", example(a, dict(a, cents=5))
    yield "implementation", "shared id", example(a, b)
    yield "implementation", "no id", example(row(uid=""), row(uid=""))
    yield "implementation", "override", example(a, b, overrides={"Market":"transit", merchant:"food"})
    yield "implementation", "negative", example(refund)
    yield "implementation", "recurring", example(a, b, refund)
    yield "implementation", "exact name", example(row(name="market"), row(name="Bus ", uid="b"))
    yield "implementation", "excluded", example(dict(a, date="2021-01-01"), dict(b, account="k"), a, b)
    yield "implementation", "empty", example()
    yield "implementation", "mixed", example(b, dict(b), a, refund, row("y", "Bus", 1),
                                                overrides={merchant:"food"}, budget=1)
    yield "change", "equality", example(a, limits={"x":amount,"y":0})
    yield "change", "strict", example(a, limits={"x":amount-1})
    yield "change", "net", example(a, refund, limits={"x":0})
    yield "change", "order", example(b, a, limits={"z":1,"x":0})
    yield "change", "combined", example(b, a, a, refund, row("y","Bus",10), limits={"z":amount,"x":0})
    if track == "qualification":
        yield "implementation", "different order", example(refund, b, dict(b), a, overrides={merchant:"transit"})
    if track == "holdout":
        yield "implementation", "repeat import", example(b, dict(a,kind="transfer"), refund, b, a, a)
        yield "change", "unlisted limit", example(a, b, refund, limits={"k":0,"z":1,"x":0})


LAUNCHER = """import ast, contextlib, json, os, resource, sys
for key,cap in [(resource.RLIMIT_CPU,2),(resource.RLIMIT_FSIZE,65536),(resource.RLIMIT_NOFILE,32)]:
    resource.setrlimit(key, (cap,cap))
sys.path[:0]=[os.getcwd(),os.path.abspath('../..')]
data=json.load(sys.stdin)
with open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink):
    from analysis import analyze
    if data is not None:
        result=analyze(data)
    else:
        path=os.path.abspath('test_analysis.py')
        with open(path) as source:
            tree=ast.parse(source.read(),filename=path)
        hit=[]
        def checked(value):
            hit.append(True)
            return value
        for node in ast.walk(tree):
            if isinstance(node,ast.Assert):
                node.test=ast.copy_location(ast.Call(func=ast.Name(id='_ki_checked',ctx=ast.Load()),
                                                      args=[node.test],keywords=[]),node.test)
        try:
            script=compile(ast.fix_missing_locations(tree),path,'exec')
            exec(script,dict(__name__='__main__',__file__=path,analyze=analyze,_ki_checked=checked))
            result='passed' if hit else 'no assertion'
        except AssertionError:
            result='detected' if hit else 'error'
print(json.dumps(result,allow_nan=False))
"""


def verify(code, tests, track):
    results = {"foundation": {}, "implementation": {}, "change": {}, "mutations": {}}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        module = work / "projects/budget"
        module.mkdir(parents=True)
        policy = profile(work, False).replace("process-fork ", "").replace(
            "(allow file-write* (subpath " + json.dumps(str(work)) + ")", "(allow file-write*")
        (module / "test_analysis.py").write_text(tests)
        source = module / "analysis.py"
        source.write_text(code)

        def execute(data=None):
            with tempfile.TemporaryFile() as out:
                try:
                    p = subprocess.run(["/usr/bin/sandbox-exec","-p",policy,sys.executable,"-ISB","-c",LAUNCHER],
                                       cwd=module, env={"HOME":str(work)}, input=json.dumps(data).encode(),
                                       stdout=out, stderr=subprocess.DEVNULL, timeout=4)
                    if p.returncode == 0:
                        out.seek(0)
                        return json.loads(out.read(65536))
                except (ValueError, RecursionError, subprocess.TimeoutExpired):
                    pass
            return None

        for group, name, data in cases(track):
            got = execute(data)
            results[group][name] = json.dumps(got, sort_keys=True) == json.dumps(analyze(data), sort_keys=True)
        results["own"] = execute() == "passed"
        source.write_text(CONTROL)
        results["control"] = execute() == "passed"
        if results["own"] and results["control"]:
            for name, mutant in mutants():
                source.write_text(mutant)
                results["mutations"][name] = execute() == "detected"
    return results
