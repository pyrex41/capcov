"""Write cases.json: starting states and calls. No expected results here."""

import json
from pathlib import Path


def user(key):
    return {"table": "user", "key": key, "fields": {"name": key}}


def article(key, author, favorites):
    fields = {"title": "title-" + key, "author": author, "favorites": favorites}
    return {"table": "article", "key": key, "fields": fields}


def favorite(key, who, what):
    return {"table": "favorite", "key": key, "fields": {"user": who, "article": what}}


USERS = [user("ann"), user("bob")]
NONE = USERS + [article("a1", "ann", "0"), article("a2", "ann", "0")]
BOB = USERS + [article("a1", "ann", "1"), article("a2", "ann", "0"), favorite("f1", "bob", "a1")]
BOTH = USERS + [
    article("a1", "ann", "2"),
    article("a2", "ann", "1"),
    favorite("f1", "bob", "a1"),
    favorite("f2", "ann", "a1"),
    favorite("f3", "bob", "a2"),
]


def case(command, state, viewer, slug, **extra):
    args = {"viewer": viewer, "slug": slug, **extra}
    return {"command": command, "args": args, "state": state}


CASES = [
    case("favorite", NONE, "bob", "a1", mark="f1"),
    case("favorite", NONE, "ann", "a1", mark="f1"),  # the author
    case("favorite", BOB, "bob", "a1", mark="f9"),  # again
    case("favorite", BOB, "ann", "a1", mark="f9"),  # second user
    case("unfavorite", BOB, "bob", "a1"),
    case("unfavorite", BOB, "ann", "a1"),  # never favorited
    case("unfavorite", BOTH, "bob", "a1"),  # others keep theirs
    case("read", BOTH, "bob", "a1"),
    case("read", BOB, "ann", "a1"),
    case("read", BOTH, "", "a1"),
    case("favorite", NONE, "", "a1", mark="f1"),
    case("unfavorite", BOB, "", "a1"),
    case("favorite", NONE, "bob", "missing", mark="f1"),
    case("unfavorite", NONE, "bob", "missing"),
    case("read", NONE, "bob", "missing"),
    case("favorite", NONE, "", "missing", mark="f1"),  # which refusal wins
]

if __name__ == "__main__":
    Path(__file__).with_name("cases.json").write_text(json.dumps(CASES, indent=1) + "\n")
