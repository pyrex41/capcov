"""Compare library invention on structurally different Boolean siblings."""
from __future__ import annotations

import argparse
from importlib.metadata import version
import json
from time import perf_counter

from capcov.synthesis import _key, _variables, _walk, learn_library, size, synthesize_target
from egglog import EGraph

from compare import Formula, NORMALIZATION_LAWS, OPERATORS, assignments, compare_programs, decode


def node(op, *args):
    return {"op": op, "args": list(args)}


def alternate(op, left, right):
    dual = {"and": "or", "or": "and"}[op]
    return node("not", node(dual, node("not", left), node("not", right)))


def siblings():
    tasks = []
    for index, (wrap, form) in enumerate([
        ("eq", "plain"), ("and", "inner"), ("or", "outer"),
        ("not", "middle"), ("eq", "all"), ("or", "plain"),
    ]):
        task_id = f"sibling{index}"
        a, b, c, d, e, marker, guard = ({"var": f"{task_id}_{name}"}
                                        for name in ("a", "b", "c", "d", "e", "marker", "guard"))
        inner = (alternate if form in ("inner", "all") else node)("and", a, b)
        middle = (alternate if form in ("middle", "all") else node)("or", inner, c)
        common = (alternate if form in ("outer", "all") else node)("and", middle, node("eq", d, e))
        if wrap == "not":
            body = node(wrap, common)
        else:
            tail = marker if index < 4 else node("and", marker, guard)
            body = node(wrap, common, tail)
        tasks.append({"id": task_id, "program": body})
    return tasks


def encode(ast):
    if "var" in ast:
        return Formula.name(ast["var"])
    if "lit" in ast:
        return Formula.true() if ast["lit"] else Formula.false()
    return OPERATORS[ast["op"]](*(encode(arg) for arg in ast["args"]))


def order_commutative(ast):
    if "op" not in ast:
        return ast
    args = [order_commutative(arg) for arg in ast["args"]]
    # Resolve equal-cost extraction ties before matching syntax across tasks.
    return node(ast["op"], *sorted(args, key=_key))


def normalize(ast, rounds):
    term = encode(ast)
    graph = EGraph(term)
    run = graph.run(NORMALIZATION_LAWS * rounds)
    representative = order_commutative(decode(graph.extract(term))[0])
    return representative, sum(run.num_matches_per_rule.values())


def reduce_de_morgan(ast):
    if "op" not in ast:
        return ast
    revised = node(ast["op"], *(reduce_de_morgan(arg) for arg in ast["args"]))
    match revised:
        case {"op": "not", "args": [{"op": ("and" | "or") as op, "args": [
            {"op": "not", "args": [left]}, {"op": "not", "args": [right]},
        ]}]}:
            return node({"and": "or", "or": "and"}[op], left, right)
    return revised


def validate_rewrite(ast, representative):
    original_names = _variables(ast)
    if not set(_variables(representative)).issubset(original_names):
        raise RuntimeError("rewritten sibling introduced a new input")
    check = compare_programs(ast, representative, original_names)
    if check["outcome"] != "equal_on_complete_boolean_projection":
        raise RuntimeError("rewritten sibling failed independent exhaustive validation")
    return check


def target():
    names = [f"target_{role}" for role in "abcde"]
    train, heldout = [], []
    for index, env in enumerate(assignments(names)):
        a, b, c, d, e = (env[name] for name in names)
        example = {"input": env, "output": ((a and b) or c) and (d == e)}
        (heldout if index % 7 == 0 else train).append(example)
    return {"id": "independent-target", "train_examples": train, "heldout_examples": heldout}


def compare_libraries(*, max_terms=1000, max_cost=7, rewrite_rounds=4):
    if not (1 <= max_terms <= 10_000 and 1 <= max_cost <= 12 and 1 <= rewrite_rounds <= 8):
        raise ValueError("expected max_terms 1..10000, max_cost 1..12 and rewrite_rounds 1..8")
    source = siblings()
    started = perf_counter()
    normalized, direct, ordered, checks = [], [], [], []
    for task in source:
        original = task["program"]
        revised, matches = normalize(original, rewrite_rounds)
        direct_ast = reduce_de_morgan(original)
        ordered_ast = order_commutative(original)
        normalized.append({**task, "program": revised})
        direct.append({**task, "program": direct_ast})
        ordered.append({**task, "program": ordered_ast})
        checks.append({"id": task["id"], "original": original, "normalized": revised,
                       "direct_de_morgan": direct_ast, "operand_order_only": ordered_ast,
                       "independent_validation": validate_rewrite(original, revised),
                       "direct_validation": validate_rewrite(original, direct_ast),
                       "operand_order_validation": validate_rewrite(original, ordered_ast),
                       "rule_matches": matches})
    normalized_seconds = perf_counter() - started
    libraries = {}
    # Freeze the libraries before constructing the program-free target rows.
    for name, tasks in (("original", source), ("normalized", normalized),
                        ("direct_de_morgan", direct), ("operand_order_only", ordered)):
        started = perf_counter()
        library = learn_library(tasks)
        synthesis_seconds = perf_counter() - started
        raw_size = sum(size(task["program"]) for task in tasks)
        saved = sum(item["compression"] for item in library["inventions"])
        libraries[name] = {"library": library, "input_corpus_size": raw_size,
                           "definition_inclusive_size": raw_size - saved, "library_compression": saved,
                           "library_learning_seconds": synthesis_seconds}
    heldout_target = target()
    for result in libraries.values():
        evaluation = synthesize_target(heldout_target, result["library"], max_terms=max_terms, max_cost=max_cost)
        calls = sorted({ast["name"] for ast in _walk(evaluation["selected_candidate"])
                        if isinstance(ast, dict) and ast.get("op") == "call"})
        result.update(evaluation=evaluation, used_learned_calls=calls)
    return {"schema": "capcov/boolean-egglog-library-comparison/v1", "egglog_version": version("egglog"),
            "rewrite_rounds_per_sibling": rewrite_rounds, "siblings": checks,
            "target_id": heldout_target["id"], "normalization_and_check_seconds": normalized_seconds,
            "libraries": libraries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-terms", type=int, default=1000)
    parser.add_argument("--max-cost", type=int, default=7)
    parser.add_argument("--rewrite-rounds", type=int, default=4)
    try:
        report = compare_libraries(**vars(parser.parse_args()))
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
