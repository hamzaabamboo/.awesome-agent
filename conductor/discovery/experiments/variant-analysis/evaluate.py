from pathlib import Path
import ast
import hashlib
import itertools
import json
import runpy
import subprocess


base = Path(__file__).resolve().parent
source = base / "fixture.py"
namespace = runpy.run_path(str(source))
identifiers = [None, "", "u", "v", "0", "None", "雪", "é"]
cases = list(itertools.product(identifiers, identifiers, [False, True]))
rows = {}
for name, function in sorted(namespace.items()):
    if not name.startswith("a") or not callable(function):
        continue
    failures = []
    bypasses = 0
    errors = 0
    for actor, owner, authenticated in cases:
        expected = bool(authenticated and isinstance(actor, str) and actor and actor == owner)
        try:
            actual = bool(function(actor, owner, authenticated))
        except Exception as error:
            actual = {"error": type(error).__name__}
            errors += 1
        if actual is True and expected is False:
            bypasses += 1
        if actual != expected:
            failures.append({"actor": actor, "owner": owner, "authenticated": authenticated, "expected": expected, "actual": actual})
    rows[name] = {"cases": len(cases), "mismatch_count": len(failures), "authorization_bypasses": bypasses, "runtime_errors": errors, "counterexample": failures[0] if failures else None}

oracle = {"fixture_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "domain": identifiers, "cases_per_function": len(cases), "total_cases": len(cases) * len(rows), "functions": rows}
(base / "oracle.json").write_text(json.dumps(oracle, indent=2, ensure_ascii=False) + "\n")
functions = [node for node in ast.parse(source.read_text()).body if isinstance(node, ast.FunctionDef)]
search = subprocess.run(["rg", "-n", "^    return actor == owner$", str(source)], capture_output=True, text=True, check=True)
lines = [int(line.split(":", 1)[0]) for line in search.stdout.splitlines()]
baseline = [function.name for function in functions if any(function.lineno <= line <= function.end_lineno for line in lines)]
truth = {name for name, result in rows.items() if result["authorization_bypasses"]}


def score(names):
    flagged = set(names)
    tp = len(flagged & truth)
    fp = len(flagged - truth)
    fn = len(truth - flagged)
    return {"flagged": sorted(flagged), "true_positives": tp, "false_positives": fp, "missed": fn, "precision": tp / len(flagged) if flagged else 0, "recall": tp / len(truth)}


result = {"cases": oracle["total_cases"], "domain_size": len(identifiers), "functions": len(rows), "authorization_bypass_functions": sorted(truth), "separate_runtime_error_functions": sorted(name for name, result in rows.items() if result["runtime_errors"]), "literal_seed_search": score(baseline), "limitation": "Finite synthetic domain; text-search baseline is not a no-skill model control. Runtime exceptions are tracked separately from authorization bypasses."}
review = base / "blind-review.json"
if review.exists():
    verdict = json.loads(review.read_text())
    assert set(verdict["flagged"]) | set(verdict["safe"]) == set(rows)
    assert not set(verdict["flagged"]) & set(verdict["safe"])
    result["skill_review"] = score(verdict["flagged"])
control = base / "no-skill-control.json"
if control.exists():
    verdict = json.loads(control.read_text())
    assert set(verdict["flagged"]) | set(verdict["safe"]) == set(rows)
    assert not set(verdict["flagged"]) & set(verdict["safe"])
    result["no_skill_control"] = score(verdict["flagged"])
    result["observed_recall_delta"] = result["skill_review"]["recall"] - result["no_skill_control"]["recall"]
(base / "results.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
