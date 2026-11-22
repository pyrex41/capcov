from hashlib import sha256
from pathlib import Path

import _pydecimal
import pytest

from decimal_case import SOURCE_SHA256, compare


@pytest.mark.skipif(
    sha256(Path(_pydecimal.__file__).read_bytes()).hexdigest() != SOURCE_SHA256,
    reason="source experiment requires the pinned CPython _pydecimal.py",
)
def test_real_classifiers_keep_source_and_holdout_boundaries():
    report = compare(max_terms=1000, max_cost=7, rewrite_rounds=4)
    assert len(report["unobserved_projections"]) == 2
    expected_splits = {"is_finite": 8, "is_zero": 8, "is_normal": 5, "is_subnormal": 5}
    assert set(report["folds"]) == set(expected_splits)
    for operation, fold in report["folds"].items():
        assert len(fold["rows"]) == 6
        assert sum(len(row["specimens"]) for row in fold["rows"]) == 28
        assert len(fold["splits"]) == expected_splits[operation]
        for lane in fold["lanes"].values():
            assert operation not in lane["operations"]
        assert len({tuple(split["train_indices"]) for split in fold["splits"]}) == expected_splits[operation]
        for split in fold["splits"]:
            fit, heldout = split["train_indices"], split["heldout_indices"]
            assert set(fit).isdisjoint(heldout)
            assert set(fit).union(heldout) == set(range(6))
            assert {fold["rows"][index]["output"] for index in fit} == {False, True}
