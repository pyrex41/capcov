"""Bounded comparison against CapCov's primitive Boolean search."""
from __future__ import annotations

import argparse
from importlib.metadata import version
from itertools import islice, product
import json
from pathlib import Path
from time import perf_counter

from capcov.boolean_search import compile_body, partitions, search
from capcov.synthesis import eval_program
from egglog import EGraph, Expr, String, StringLike, get_callable_args, method, rewrite, ruleset, vars_


class Formula(Expr):
    # The string payload contributes the one AST node cost for a variable.
    @method(cost=0)
    @classmethod
    def name(cls, name: StringLike) -> Formula: ...

    @classmethod
    def false(cls) -> Formula: ...

    @classmethod
    def true(cls) -> Formula: ...

    def negate(self) -> Formula: ...

    def both(self, other: Formula) -> Formula: ...

    def either(self, other: Formula) -> Formula: ...

    def equal(self, other: Formula) -> Formula: ...


x, y = vars_("x y", Formula)
false, true = Formula.false(), Formula.true()
PRIMITIVE_IDENTITIES = (
    lambda x, y: (false.negate(), true),
    lambda x, y: (true.negate(), false),
    lambda x, y: (x.negate().negate(), x),
    lambda x, y: (x.both(y), y.both(x)),
    lambda x, y: (x.either(y), y.either(x)),
    lambda x, y: (x.equal(y), y.equal(x)),
    lambda x, y: (x.both(false), false),
    lambda x, y: (x.both(true), x),
    lambda x, y: (x.both(x), x),
    lambda x, y: (x.either(false), x),
    lambda x, y: (x.either(true), true),
    lambda x, y: (x.either(x), x),
    lambda x, y: (x.equal(false), x.negate()),
    lambda x, y: (x.equal(true), x),
    lambda x, y: (x.equal(x), true),
)
DE_MORGAN_IDENTITIES = (
    lambda x, y: (x.negate().both(y.negate()).negate(), x.either(y)),
    lambda x, y: (x.negate().either(y.negate()).negate(), x.both(y)),
)
LAWS = ruleset(*(rewrite(lhs).to(rhs) for lhs, rhs in (identity(x, y) for identity in PRIMITIVE_IDENTITIES)))
NORMALIZATION_LAWS = LAWS | ruleset(
    *(rewrite(lhs).to(rhs) for lhs, rhs in (identity(x, y) for identity in DE_MORGAN_IDENTITIES))
)
OPERATORS = {"not": Formula.negate, "and": Formula.both, "or": Formula.either, "eq": Formula.equal}


def decode(term):
    match get_callable_args(term, Formula.name):
        case (String(name),):
            return {"var": name}, 1
    if get_callable_args(term, Formula.false) is not None:
        return {"lit": False}, 1
    if get_callable_args(term, Formula.true) is not None:
        return {"lit": True}, 1
    for op, constructor in OPERATORS.items():
        args = get_callable_args(term, constructor)
        if args is not None:
            children, costs = zip(*(decode(arg) for arg in args))
            return {"op": op, "args": list(children)}, 1 + sum(costs)
    raise ValueError(f"unknown extracted term {term!r}")


def generate(cost, names, levels):
    if cost == 1:
        yield from (Formula.name(name) for name in names)
        yield false
        yield true
        return
    for op, constructor in OPERATORS.items():
        arity = 1 if op == "not" else 2
        for costs in partitions(cost - 1, arity, levels):
            for args in product(*(levels[c] for c in costs)):
                yield constructor(*args)


def egglog_search(examples, *, max_terms, max_cost, rewrite_rounds):
    names = sorted(examples[0]["input"])
    mask = (1 << len(examples)) - 1
    goal = sum(int(row["output"]) << i for i, row in enumerate(examples))
    variable_bits = tuple(sum(int(row["input"][name]) << i for i, row in enumerate(examples))
                          for name in names)
    graph = EGraph()
    levels = [[] for _ in range(max_cost + 1)]
    attempts = 0
    rule_matches = 0
    batches = 0
    extracted = 0
    scored = 0

    def result(program, cost, stop):
        return {"program": program, "cost": cost, "stop": stop, "attempts": attempts,
                "retained": sum(map(len, levels)), "rule_matches": rule_matches, "batches": batches,
                "extracted": extracted, "scored": scored}

    for cost in range(1, max_cost + 1):
        expressions = list(islice(generate(cost, names, levels), max_terms - attempts))
        if not expressions:
            continue
        attempts += len(expressions)
        graph.register(*expressions)
        run = graph.run(LAWS * rewrite_rounds)
        batches += 1
        rule_matches += sum(run.num_matches_per_rule.values())
        representatives = set()
        for expression in expressions:
            representative, native_cost = graph.extract(expression, include_cost=True)
            extracted += 1
            ast, extracted_cost = decode(representative)
            if extracted_cost != native_cost or extracted_cost > cost:
                raise RuntimeError("egglog extraction violated the DSL cost model")
            if extracted_cost < cost or representative in representatives:
                continue
            representatives.add(representative)
            levels[cost].append(representative)
            scored += 1
            if compile_body(ast, names, mask, {})(variable_bits) == goal:
                return result(ast, extracted_cost, "fit")
        if attempts == max_terms:
            return result(None, None, "term_budget")
    return result(None, None, "cost_budget")


def assignments(names):
    for values in product((False, True), repeat=len(names)):
        yield dict(zip(names, values))


def compare_programs(a, b, names):
    if a is None or b is None:
        return {"outcome": "unavailable"}
    count = 0
    for env in assignments(names):
        count += 1
        a_prediction, b_prediction = eval_program(a, env), eval_program(b, env)
        if a_prediction != b_prediction:
            return {"outcome": "disagreement", "inputs_checked": count, "input": env,
                    "first_prediction": a_prediction, "second_prediction": b_prediction}
    return {"outcome": "equal_on_complete_boolean_projection", "inputs_checked": count}


def compare(contract, *, max_terms=1000, max_cost=7, rewrite_rounds=4, max_probes=1):
    if not (1 <= max_terms <= 10_000 and 1 <= max_cost <= 12 and 1 <= rewrite_rounds <= 8
            and 0 <= max_probes <= 8):
        raise ValueError("expected max_terms 1..10000, max_cost 1..12, rewrite_rounds 1..8 and max_probes 0..8")
    known = contract["examples"]
    if not known or len(known) > 256 or len(known[0]["input"]) > 8:
        raise ValueError("expected 1..256 fit rows with at most 8 Boolean variables")
    names = sorted(known[0]["input"])
    labels = {}
    for row in known:
        env, output = row["input"], row["output"]
        if sorted(env) != names or type(output) is not bool or any(type(v) is not bool for v in env.values()):
            raise ValueError("fit examples must share Boolean inputs and a Boolean output")
        key = tuple(env[name] for name in names)
        if key in labels and labels[key] != output:
            raise ValueError("known answers conflict on the supplied feature representation")
        labels[key] = output

    limits = {"max_terms": max_terms, "max_cost": max_cost}
    engines = {
        "baseline": lambda rows: search(rows, {}, **limits),
        "egglog": lambda rows: egglog_search(rows, **limits, rewrite_rounds=rewrite_rounds),
    }

    def run(engine, rows):
        started = perf_counter()
        result = engine(rows)
        result["elapsed_seconds"] = perf_counter() - started
        program = result["program"]
        if program is not None and any(eval_program(program, row["input"]) != row["output"] for row in rows):
            raise RuntimeError("candidate failed the independent interpreter")
        result["checked_fit_rows"] = len(rows) if program is not None else 0
        return result

    offered = contract.get("reachable_inputs", [])
    report = {"id": contract["id"], "fit_rows": len(known), "inputs": names,
              "limits": {**limits, "rewrite_rounds_per_batch": rewrite_rounds, "max_probes": max_probes},
              "offered_probes": len(offered), "unexamined_probes": max(0, len(offered) - max_probes)}
    for name, engine in engines.items():
        primary = run(engine, known)
        report[name] = primary
        primary["probes"] = []
        for probe in offered[:max_probes]:
            env = probe["input"]
            if sorted(env) != names or any(type(v) is not bool for v in env.values()):
                raise ValueError("probes must share the contract's Boolean inputs")
            row = {"id": probe["id"], "input": env}
            primary["probes"].append(row)
            if tuple(env[key] for key in names) in labels:
                row["outcome"] = "already_observed"
            elif primary["program"] is None:
                row["outcome"] = "unavailable_without_fit"
            else:
                prediction = eval_program(primary["program"], env)
                alternate = run(engine, [*known, {"input": env, "output": not prediction}])
                row.update(first_prediction=prediction, search=alternate)
                if alternate["program"] is None:
                    row["outcome"] = "no_witness_within_budget"
                else:
                    row.update(outcome="disagreement", second_prediction=not prediction)
    report["program_comparison"] = compare_programs(report["baseline"]["program"], report["egglog"]["program"], names)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=Path(__file__).with_name("cases.json"))
    parser.add_argument("--max-terms", type=int, default=1000)
    parser.add_argument("--max-cost", type=int, default=7)
    parser.add_argument("--rewrite-rounds", type=int, default=4)
    parser.add_argument("--max-probes", type=int, default=1)
    args = parser.parse_args()
    cases = json.loads(args.input.read_text())
    if isinstance(cases, dict) and "target" in cases:
        cases = [cases["target"]]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 16:
        parser.error("expected 1..16 cases")
    try:
        results = [compare(contract, max_terms=args.max_terms, max_cost=args.max_cost,
                           rewrite_rounds=args.rewrite_rounds, max_probes=args.max_probes)
                   for contract in cases]
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps({"schema": "capcov/boolean-egglog-comparison/v1", "egglog_version": version("egglog"),
                      "cases": results}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
