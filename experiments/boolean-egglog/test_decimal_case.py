from hashlib import sha256
from pathlib import Path

import _pydecimal
import pytest

from capcov.synthesis import eval_program

from decimal_case import SOURCE_SHA256, compare


@pytest.mark.skipif(
    sha256(Path(_pydecimal.__file__).read_bytes()).hexdigest() != SOURCE_SHA256,
    reason="source experiment requires the pinned CPython _pydecimal.py",
)
def test_real_classifiers_keep_source_and_holdout_boundaries():
    report = compare(max_terms=1000, max_cost=7, rewrite_rounds=4)
    assert len(report["unobserved_projections"]) == 2
    expected = {
        # Cost, balanced pairs, correct holdout predictions, all-correct pairs.
        "is_finite": (58, 8, 20, 3),
        "is_zero": (54, 8, 19, 0),
        "is_normal": (42, 5, 6, 0),
        "is_subnormal": (40, 5, 14, 0),
    }
    lane_names = {"original", "direct", "egglog"}
    assert set(report["folds"]) == set(expected)
    for operation, fold in report["folds"].items():
        cost, pair_count, correct, passed = expected[operation]
        independent_scores = {name: [] for name in lane_names}
        assert set(fold["lanes"]) == lane_names
        assert len(fold["rows"]) == 6
        assert sum(len(row["specimens"]) for row in fold["rows"]) == 28
        assert len(fold["splits"]) == pair_count
        for name, lane in fold["lanes"].items():
            assert operation not in lane["operations"]
            assert lane["input_corpus_size"] == lane["definition_inclusive_size"] == cost
            assert lane["library"] == {
                "schema": "capcov/synthesis-library/v1", "library": {}, "inventions": [],
            }
            assert lane["library_compression"] == 0
            for result in lane["operations"].values():
                assert not result["changed_beyond_operand_order"]
                assert result["equivalence"]["outcome"] == "equal_on_complete_boolean_projection"
                if name != "original":
                    assert result["stable"]
        assert len({tuple(split["train_indices"]) for split in fold["splits"]}) == pair_count
        for split in fold["splits"]:
            fit, heldout = split["train_indices"], split["heldout_indices"]
            assert set(fit).isdisjoint(heldout)
            assert set(fit).union(heldout) == set(range(6))
            assert {fold["rows"][index]["output"] for index in fit} == {False, True}
            assert set(split["lanes"]) == lane_names
            original = split["lanes"]["original"]["evaluation"]["selected_candidate"]
            for name, lane in split["lanes"].items():
                evaluation = lane["evaluation"]
                selected = evaluation["selected_candidate"]
                assert selected is not None
                assert selected == original
                outcomes = [
                    eval_program(selected, fold["rows"][index]["input"], {})
                    == fold["rows"][index]["output"]
                    for index in heldout
                ]
                assert evaluation["candidate_correct"] == sum(outcomes)
                assert evaluation["candidate_heldout_pass"] == all(outcomes)
                independent_scores[name].append(outcomes)
        for scores in independent_scores.values():
            assert sum(map(sum, scores)) == correct
            assert sum(map(all, scores)) == passed
