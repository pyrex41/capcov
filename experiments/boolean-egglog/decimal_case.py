"""Test Boolean normalization on source-pinned CPython Decimal classifiers."""
from __future__ import annotations

import _decimal
import _pydecimal
import argparse
import ast
from hashlib import sha256
from importlib.metadata import version
from itertools import product
import json
from pathlib import Path
import sys
from time import perf_counter

from capcov.synthesis import eval_program, learn_library, size, synthesize_target
from egglog import EGraph

from compare import NORMALIZATION_LAWS, assignments, decode
from library_case import encode, node, order_commutative, validate_rewrite


SOURCE_SHA256 = "b9da2f4c7c740b8ff0d9fa57a0c567898569e5ee740b83c8aef7222fe953e103"
CORPUS = ("__bool__", "is_finite", "is_zero", "is_normal", "is_subnormal")
FIELDS = ("special", "zero_coefficient", "adjusted_ge_emin")
# Include both normal and subnormal concrete values under each context,
# signed zeros, and exceptional values with and without a payload.
VALUES = (
    "0", "-0E-7", "0E+7", "1", "-1", "1E-4", "-1E-5", "1E-7",
    "Infinity", "-Infinity", "NaN", "-NaN123", "sNaN", "sNaN42",
)
EMINS = (-6, -4)
EXPLICIT_CONTEXT = ast.parse("context = getcontext()").body[0]
DEFAULT_CONTEXT = ast.dump(ast.parse("context is None", mode="eval").body)


def source_methods():
    path = Path(_pydecimal.__file__)
    source = path.read_bytes()
    observed = sha256(source).hexdigest()
    if observed != SOURCE_SHA256:
        raise ValueError(f"expected pinned _pydecimal.py SHA-256 {SOURCE_SHA256}, observed {observed}")
    cls, = [item for item in ast.parse(source).body if isinstance(item, ast.ClassDef) and item.name == "Decimal"]
    return {item.name: item for item in cls.body if isinstance(item, ast.FunctionDef) and item.name in CORPUS}


def expression(expr, source):
    match expr:
        case ast.UnaryOp(op=ast.Not(), operand=value):
            return node("not", expression(value, source))
        case ast.BoolOp(op=ast.And() | ast.Or(), values=[left, right]):
            return node(type(expr.op).__name__.lower(), expression(left, source), expression(right, source))
        case ast.Name(id="self"):
            return source["__bool__"]
        case _:
            atoms = {
                "self._is_special": ("special", False),
                "self._int == '0'": ("zero_coefficient", False),
                "self._int != '0'": ("zero_coefficient", True),
                "context.Emin <= self.adjusted()": ("adjusted_ge_emin", False),
                "self.adjusted() < context.Emin": ("adjusted_ge_emin", True),
            }
            try:
                field, negate = atoms[ast.unparse(expr)]
            except KeyError as error:
                raise ValueError(f"unsupported source expression {ast.unparse(expr)}") from error
            term = {"var": field}
            return node("not", term) if negate else term


def translate(method, source):
    body = method.body[1:] if ast.get_docstring(method) is not None else method.body
    match body:
        case [ast.Return(value=value)]:
            return expression(value, source)
        case [
            ast.If(test=guard, body=[ast.Return(value=ast.Constant(value=False))], orelse=[]),
            ast.If(test=condition, body=[default], orelse=[]),
            ast.Return(value=value),
        ] if ast.dump(condition) == DEFAULT_CONTEXT and ast.dump(default) == ast.dump(EXPLICIT_CONTEXT):
            # All specimens supply a context, so the assignment is unreachable.
            return node("and", node("not", expression(guard, source)), expression(value, source))
        case _:
            raise ValueError(f"unsupported source control flow in {method.name}")


def direct_pass(ast):
    """Bottom-up reducing identities for the same law set as egglog."""
    if "op" not in ast:
        return ast
    op = ast["op"]
    args = [direct_pass(arg) for arg in ast["args"]]
    term = node(op, *args)
    if op == "not":
        arg, = args
        if "lit" in arg:
            return {"lit": not arg["lit"]}
        if arg.get("op") == "not":
            return arg["args"][0]
        match arg:
            case {"op": ("and" | "or") as inner, "args": [
                {"op": "not", "args": [left]}, {"op": "not", "args": [right]},
            ]}:
                return node({"and": "or", "or": "and"}[inner], left, right)
        return term

    left, right = args
    if left == right:
        return {"lit": True} if op == "eq" else left
    if "lit" in right:
        left, right = right, left
    if "lit" in left:
        if op == "eq":
            return right if left["lit"] else direct_pass(node("not", right))
        return left if left["lit"] == (op == "or") else right
    return order_commutative(term)


def direct_normalize(program, rounds):
    for step in range(1, rounds + 1):
        revised = direct_pass(program)
        if revised == program:
            return revised, {"passes": step, "stable": True}
        program = revised
    return program, {"passes": rounds, "stable": False}


def egglog_normalize(program, rounds):
    term = encode(program)
    graph = EGraph(term)
    reports = []
    for _ in range(rounds):
        report = graph.run(NORMALIZATION_LAWS)
        reports.append({"matches": sum(report.num_matches_per_rule.values()), "updated": report.updated})
        if not report.updated:
            break
    representative, _ = decode(graph.extract(term))
    return order_commutative(representative), {"rounds": reports, "stable": not reports[-1]["updated"]}


def observe(operation):
    grouped = {}
    for value, emin in product(VALUES, EMINS):
        py = _pydecimal.Decimal(value)
        c = _decimal.Decimal(value)
        py_args = (_pydecimal.Context(Emin=emin),) if operation in ("is_normal", "is_subnormal") else ()
        c_args = (_decimal.Context(Emin=emin),) if py_args else ()
        expected = getattr(c, operation)(*c_args)
        if getattr(py, operation)(*py_args) != expected:
            raise RuntimeError(f"Python/C classification disagreement in {operation}: {value}, Emin={emin}")
        key = (bool(py._is_special), py._int == "0", py.adjusted() >= emin)
        row = grouped.setdefault(key, {"input": dict(zip(FIELDS, key)), "output": expected, "specimens": []})
        if row["output"] != expected:
            raise RuntimeError(f"projection is ambiguous in the specimens for {operation}: {key}")
        row["specimens"].append({"value": value, "emin": emin})
    return [grouped[key] for key in sorted(grouped)]


def freeze(programs, rounds):
    lanes = {}
    for name in ("original", "direct", "egglog"):
        started = perf_counter()
        tasks, details = [], {}
        for operation, original in programs.items():
            if name == "direct":
                program, status = direct_normalize(original, rounds)
            elif name == "egglog":
                program, status = egglog_normalize(original, rounds)
            else:
                program, status = original, {}
            tasks.append({"id": operation, "program": program})
            details[operation] = {
                "program": program,
                "changed_beyond_operand_order": order_commutative(program) != order_commutative(original),
                "equivalence": validate_rewrite(original, program),
                **status,
            }
        elapsed = perf_counter() - started
        started = perf_counter()
        library = learn_library(tasks)
        learning_seconds = perf_counter() - started
        corpus = sum(size(task["program"]) for task in tasks)
        savings = sum(invention["compression"] for invention in library["inventions"])
        lanes[name] = {
            "operations": details, "normalization_and_validation_seconds": elapsed,
            "learning_seconds": learning_seconds, "input_corpus_size": corpus,
            "library_compression": savings, "definition_inclusive_size": corpus - savings,
            "library": library,
        }
    return lanes


def evaluate_splits(operation, rows, lanes, *, max_terms, max_cost):
    labels = {label: [index for index, row in enumerate(rows) if row["output"] == label] for label in (False, True)}
    if not all(labels.values()):
        raise RuntimeError(f"missing output class for {operation}")
    examples = [{key: row[key] for key in ("input", "output")} for row in rows]
    splits = []
    for fit in product(labels[False], labels[True]):
        heldout = [index for index in range(len(rows)) if index not in fit]
        target = {
            "id": f"{operation}:{fit[0]}-{fit[1]}",
            "train_examples": [examples[index] for index in fit],
            "heldout_examples": [examples[index] for index in heldout],
        }
        evaluations = {}
        for name, lane in lanes.items():
            started = perf_counter()
            evaluations[name] = {
                "evaluation": synthesize_target(target, lane["library"], max_terms=max_terms, max_cost=max_cost),
                "elapsed_seconds": perf_counter() - started,
            }
        splits.append({"train_indices": fit, "heldout_indices": heldout, "lanes": evaluations})
    return splits


def compare(*, max_terms, max_cost, rewrite_rounds):
    if not (1 <= max_terms <= 10_000 and 1 <= max_cost <= 12 and 1 <= rewrite_rounds <= 8):
        raise ValueError("expected max_terms 1..10000, max_cost 1..12 and rewrite_rounds 1..8")
    methods = source_methods()
    if set(methods) != set(CORPUS):
        raise ValueError("pinned Decimal lacks expected classifiers")
    # Keep __bool__ in training for every fold. It is the source operation used
    # by Python to resolve the two real `not self` guards.
    truthiness = translate(methods["__bool__"], {})
    folds = {}
    for operation in CORPUS[1:]:
        programs = {
            sibling: translate(methods[sibling], {"__bool__": truthiness})
            for sibling in CORPUS if sibling != operation
        }
        lanes = freeze(programs, rewrite_rounds)
        for sibling, program in programs.items():
            if any(eval_program(program, row["input"], {}) != row["output"] for row in observe(sibling)):
                raise RuntimeError(f"source translation disagrees with _decimal for {sibling}")
        rows = observe(operation)
        folds[operation] = {
            "rows": rows, "lanes": lanes,
            "splits": evaluate_splits(operation, rows, lanes, max_terms=max_terms, max_cost=max_cost),
        }
    rows = observe(CORPUS[1])
    return {
        "schema": "capcov/boolean-egglog-decimal-comparison/v1",
        "provenance": {
            "implementation": sys.implementation.name, "python_version": sys.version,
            "source": "https://github.com/python/cpython/blob/v3.14.7/Lib/_pydecimal.py",
            "source_sha256": SOURCE_SHA256,
            "oracle": "_decimal", "oracle_sha256": sha256(Path(_decimal.__file__).read_bytes()).hexdigest(),
            "libmpdec_version": _decimal.__libmpdec_version__,
            "egglog_version": version("egglog"),
        },
        "limits": {"max_terms": max_terms, "max_cost": max_cost, "rewrite_rounds": rewrite_rounds},
        "unobserved_projections": [inputs for inputs in assignments(FIELDS) if all(row["input"] != inputs for row in rows)],
        "folds": folds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-terms", type=int, default=1000)
    parser.add_argument("--max-cost", type=int, default=7)
    parser.add_argument("--rewrite-rounds", type=int, default=4)
    try:
        report = compare(**vars(parser.parse_args()))
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
