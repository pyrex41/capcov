import json
from pathlib import Path

import pytest

pytest.importorskip("egglog")
from egglog import EGraph

from compare import (DE_MORGAN_IDENTITIES, NORMALIZATION_LAWS, PRIMITIVE_IDENTITIES, Formula, compare,
                     compare_programs, decode)
import library_case


CASES = json.loads(Path(__file__).with_name("cases.json").read_text())


def test_fit_agreement_leaves_a_sparse_disagreement():
    report = compare(CASES[0])
    assert report["program_comparison"] == {
        "outcome": "equal_on_complete_boolean_projection", "inputs_checked": 4,
    }
    for engine in ("baseline", "egglog"):
        fit = report[engine]
        assert fit["checked_fit_rows"] == 2
        probe, = fit["probes"]
        assert probe["outcome"] == "disagreement"
        assert probe["search"]["checked_fit_rows"] == 3
        disagreement = compare_programs(fit["program"], probe["search"]["program"], report["inputs"])
        assert disagreement["outcome"] == "disagreement"


def test_composed_fit_uses_native_rewrites_and_matches_the_full_projection():
    report = compare(CASES[1])
    assert report["egglog"]["rule_matches"] > 0
    for engine in ("baseline", "egglog"):
        assert report[engine]["stop"] == "fit"
        assert report[engine]["cost"] == 4
        assert report[engine]["checked_fit_rows"] == 4
    assert report["program_comparison"]["outcome"] == "equal_on_complete_boolean_projection"


@pytest.mark.parametrize(("limits", "reason"), [
    ({"max_cost": 3}, "cost_budget"), ({"max_terms": 1}, "term_budget"),
])
def test_exhausting_limits_leaves_the_fit_unavailable(limits, reason):
    report = compare(CASES[1], **limits)
    assert report["program_comparison"] == {"outcome": "unavailable"}
    for engine in ("baseline", "egglog"):
        assert report[engine]["program"] is None
        assert report[engine]["stop"] == reason


def test_same_egraph_keeps_variables_that_share_observed_columns_separate():
    a, b = map(Formula.name, ("a", "b"))
    identity = a.both(Formula.true())
    graph = EGraph(a, b, identity)
    graph.run(NORMALIZATION_LAWS * 4)
    graph.check(a == identity)
    graph.check_fail(a == b)


@pytest.mark.parametrize("identity", PRIMITIVE_IDENTITIES + DE_MORGAN_IDENTITIES)
def test_rewrite_identity_on_complete_boolean_domain(identity):
    a, b = map(Formula.name, ("a", "b"))
    left, right = identity(a, b)
    check = compare_programs(decode(left)[0], decode(right)[0], ["a", "b"])
    assert check == {"outcome": "equal_on_complete_boolean_projection", "inputs_checked": 4}


def test_normalized_siblings_yield_a_validated_reusable_call(monkeypatch):
    report = library_case.compare_libraries()
    assert {row["id"] for row in report["siblings"]}.isdisjoint({report["target_id"]})
    assert sum(row["independent_validation"]["inputs_checked"] for row in report["siblings"]) == 480
    assert all(row["independent_validation"]["outcome"] == "equal_on_complete_boolean_projection"
               for row in report["siblings"])
    for method in ("direct_validation", "operand_order_validation"):
        assert all(row[method]["outcome"] == "equal_on_complete_boolean_projection"
                   for row in report["siblings"])
        assert sum(row[method]["inputs_checked"] for row in report["siblings"]) == 480
    original, normalized = (report["libraries"][key] for key in ("original", "normalized"))
    assert original["definition_inclusive_size"] == 173
    assert normalized["definition_inclusive_size"] == 128
    assert normalized["library_compression"] == 10
    assert original["evaluation"]["search"]["candidate"]["stop"] == "term_budget"
    assert not original["used_learned_calls"]
    call, = normalized["used_learned_calls"]
    assert normalized["library"]["library"][call]["support"] == 6
    evaluation = normalized["evaluation"]
    assert evaluation["selected_candidate"]["op"] == "call"
    assert evaluation["candidate_correct"] == evaluation["sealed_count"] == 5

    direct = report["libraries"]["direct_de_morgan"]
    assert direct["input_corpus_size"] == normalized["input_corpus_size"] == 138
    assert direct["definition_inclusive_size"] == normalized["definition_inclusive_size"]
    assert direct["evaluation"]["search"]["candidate"]["attempts"] == evaluation["search"]["candidate"]["attempts"] == 8
    assert direct["evaluation"]["candidate_correct"] == 5
    assert direct["used_learned_calls"]
    ordered = report["libraries"]["operand_order_only"]
    assert ordered["definition_inclusive_size"] == original["definition_inclusive_size"]
    assert ordered["evaluation"]["search"]["candidate"]["stop"] == "term_budget"

    target = library_case.target()
    for row in target["heldout_examples"]:
        row["output"] = not row["output"]
    monkeypatch.setattr(library_case, "target", lambda: target)
    changed = library_case.compare_libraries()["libraries"]["normalized"]
    assert changed["library"] == normalized["library"]
    assert changed["evaluation"]["selected_candidate"] == evaluation["selected_candidate"]
    assert changed["evaluation"]["candidate_correct"] == 0
