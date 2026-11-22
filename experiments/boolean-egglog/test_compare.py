import json
from pathlib import Path

import pytest

pytest.importorskip("egglog")
from compare import compare, compare_programs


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
