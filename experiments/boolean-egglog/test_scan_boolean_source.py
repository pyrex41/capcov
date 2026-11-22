from collections import Counter
from hashlib import sha256

import pytest

from scan_boolean_source import alpha_project, go_candidates, node, scan


def test_go_projection_stream_requires_matching_bytes_and_rows(tmp_path):
    stream = tmp_path / "go-expressions.jsonl"
    original = b'{"line":1}\n{"line":2}\n'
    provenance = {"stream_sha256": sha256(original).hexdigest(), "row_count": 2}
    stream.write_bytes(original)
    assert list(go_candidates(stream, provenance)) == [{"line": 1}, {"line": 2}]

    stream.write_bytes(original.replace(b'2', b'3'))
    with pytest.raises(ValueError, match="does not match"):
        list(go_candidates(stream, provenance))

    stream.write_bytes(original.splitlines(keepends=True)[0])
    with pytest.raises(ValueError, match="does not match"):
        list(go_candidates(stream, provenance))

    stream.write_bytes(original)
    with pytest.raises(ValueError, match="does not match"):
        list(go_candidates(stream, {**provenance, "row_count": 3}))


def test_unchanged_shapes_preserve_atom_identity_and_cover_every_site():
    left = {"var": "left"}
    right = {"var": "right"}
    before = node("or", left, node("and", right, left))
    renamed = node("or", right, node("and", left, right))
    different = node("or", left, node("and", left, right))
    assert alpha_project(before) == alpha_project(renamed)
    assert alpha_project(before) != alpha_project(different)

    counts = Counter()
    reductions, egglog_only = scan([{"expr": term} for term in (before, renamed, different)], counts)
    assert reductions == egglog_only == []
    assert counts["direct_unchanged"] == 3
    assert counts["direct_unchanged_alpha_shapes"] == 2
    assert counts["unchanged_egglog_smaller"] == 0
