"""Screen installed public source syntax for normalization differences."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import sysconfig

from decimal_case import direct_normalize, egglog_normalize
from library_case import node, order_commutative, validate_rewrite


MAX_FILES = 6_000
MAX_EXPRESSIONS = 100_000
MAX_NODES = 31
MAX_ATOMS = 8
ROUNDS = 4


def project(expr):
    match expr:
        case ast.UnaryOp(op=ast.Not(), operand=child):
            return node("not", project(child))
        case ast.BoolOp(op=op, values=values):
            operator = type(op).__name__.lower()
            left = project(values[0])
            for right in values[1:]:
                left = node(operator, left, project(right))
            return left
        case ast.Constant(value=bool(value)):
            return {"lit": value}
        case _:
            return {"var": ast.unparse(expr)}


def python_candidates(counts, manifest):
    stdlib = Path(sysconfig.get_path("stdlib"))
    for path in sorted(stdlib.rglob("*.py")):
        rel = path.relative_to(stdlib)
        if any(part in ("site-packages", "test", "tests", "testdata") for part in rel.parts):
            continue
        if path.name.startswith("test_"):
            continue
        counts["files"] += 1
        if counts["files"] > MAX_FILES:
            raise ValueError("Python file limit exceeded")
        source = path.read_bytes()
        manifest.update(f"{rel.as_posix()} {hashlib.sha256(source).hexdigest()}\n".encode())
        tree = ast.parse(source, filename=rel.as_posix())
        for expr in ast.walk(tree):
            if isinstance(expr, ast.BoolOp) or isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
                yield {"file": rel.as_posix(), "line": expr.lineno, "expr": project(expr)}


def walk(term):
    yield term
    for child in term.get("args", []):
        yield from walk(child)


def scan(candidates, counts):
    evidence = []
    for row in candidates:
        term = row["expr"]
        counts["expressions"] += 1
        if counts["expressions"] > MAX_EXPRESSIONS:
            raise ValueError("expression limit exceeded")
        parts = list(walk(term))
        atoms = {part["var"] for part in parts if "var" in part}
        if len(parts) > MAX_NODES or len(atoms) > MAX_ATOMS:
            counts["over_bounds"] += 1
            continue
        original = order_commutative(term)
        direct_one, _ = direct_normalize(term, 1)
        direct, direct_status = direct_normalize(term, ROUNDS)
        if direct == original:
            counts["unchanged_skipped"] += 1
            continue
        counts["direct_reduced"] += 1
        egglog, run = egglog_normalize(term, ROUNDS)
        validate_rewrite(term, direct)
        validate_rewrite(term, egglog)
        counts["multiple_direct_passes"] += direct_one != direct
        counts["egglog_different"] += egglog != direct
        counts["egglog_smaller"] += sum(1 for _ in walk(egglog)) < sum(1 for _ in walk(direct))
        counts["direct_round_limit"] += not direct_status["stable"]
        counts["egglog_round_limit"] += not run["stable"]
        evidence.append(dict(row, direct_one=direct_one, direct=direct, egglog=egglog, egglog_run=run))
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go-expressions", type=Path, help="JSONL emitted by scan_go.go")
    args = parser.parse_args()
    counts = Counter()
    manifest = hashlib.sha256()
    if args.go_expressions is None:
        source = "installed CPython standard library"
        reduced = scan(python_candidates(counts, manifest), counts)
    else:
        source = "Go AST projections"
        with args.go_expressions.open() as stream:
            reduced = scan(map(json.loads, stream), counts)
    print(json.dumps({
        "source": source,
        "python_source_manifest_sha256": manifest.hexdigest() if args.go_expressions is None else None,
        "limits": {"files": MAX_FILES, "expressions": MAX_EXPRESSIONS, "nodes": MAX_NODES,
                   "atoms": MAX_ATOMS, "rewrite_rounds": ROUNDS},
        "counts": counts,
        "reductions": reduced,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
