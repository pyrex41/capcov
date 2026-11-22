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


def alpha_project(term):
    names = {}

    def rename(part):
        if "var" in part:
            atom = part["var"]
            return {"var": names.setdefault(atom, f"a{len(names)}")}
        if "op" in part:
            return node(part["op"], *(rename(child) for child in part["args"]))
        return part

    return rename(term)


def scan(candidates, counts):
    evidence, egglog_only = [], []
    unchanged_shapes = {}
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
            counts["direct_unchanged"] += 1
            shape = alpha_project(term)
            key = json.dumps(shape, sort_keys=True)
            if key not in unchanged_shapes:
                egglog, run = egglog_normalize(shape, ROUNDS)
                validate_rewrite(shape, egglog)
                unchanged_shapes[key] = (egglog, run["stable"])
            egglog, stable = unchanged_shapes[key]
            counts["unchanged_egglog_round_limit"] += not stable
            smaller = sum(1 for _ in walk(egglog)) < len(parts)
            differs = egglog != order_commutative(shape)
            counts["unchanged_egglog_smaller"] += smaller
            counts["unchanged_egglog_different_on_alpha_form"] += differs
            if differs:
                egglog_only.append(dict(row, alpha_form=shape, egglog=egglog, smaller=smaller, stable=stable))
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
    counts["direct_unchanged_alpha_shapes"] = len(unchanged_shapes)
    return evidence, egglog_only


def go_candidates(expressions, provenance):
    digest = hashlib.sha256()
    row_count = 0
    with expressions.open("rb") as stream:
        for line in stream:
            digest.update(line)
            row_count += 1
            yield json.loads(line)
    if row_count != provenance["row_count"] or digest.hexdigest() != provenance["stream_sha256"]:
        raise ValueError("Go projection stream does not match the provenance row count and SHA-256")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go-expressions", type=Path, help="JSONL emitted by scan_go.go")
    parser.add_argument("--go-provenance", type=Path, help="JSON provenance emitted to stderr by scan_go.go")
    args = parser.parse_args()
    if (args.go_expressions is None) != (args.go_provenance is None):
        parser.error("--go-expressions and --go-provenance must be supplied together")
    counts = Counter()
    manifest = hashlib.sha256()
    go_provenance = None
    if args.go_expressions is None:
        source = "installed CPython standard library"
        reduced, egglog_only = scan(python_candidates(counts, manifest), counts)
    else:
        source = "Go AST projections"
        go_provenance = json.loads(args.go_provenance.read_bytes())
        reduced, egglog_only = scan(go_candidates(args.go_expressions, go_provenance), counts)
        counts["files"] = go_provenance["file_count"]
    print(json.dumps({
        "source": source,
        "python_source_manifest_sha256": manifest.hexdigest() if args.go_expressions is None else None,
        "go_provenance": go_provenance,
        "limits": {"files": MAX_FILES, "expressions": MAX_EXPRESSIONS, "nodes": MAX_NODES,
                   "atoms": MAX_ATOMS, "rewrite_rounds": ROUNDS},
        "counts": counts,
        "reductions": reduced,
        "egglog_only_on_alpha_form": egglog_only,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
