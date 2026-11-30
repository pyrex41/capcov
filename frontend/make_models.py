"""The callee model for linking: favorites.ops plus a "request" argument."""

from pathlib import Path

here = Path(__file__).parent
text = (here.parent / "favorites/favorites.ops").read_text()
for old, new in (
    ('[command "favorite" ["viewer" "slug" "mark"]', '[command "favorite" ["viewer" "slug" "mark" "request"]'),
    ('[command "unfavorite" ["viewer" "slug"]', '[command "unfavorite" ["viewer" "slug" "request"]'),
):
    assert text.count(old) == 1, old
    text = text.replace(old, new)
(here / "backend.ops").write_text(text)
