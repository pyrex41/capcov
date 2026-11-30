"""Turn the browser recording into capcov histories and judge them.

Run inside capcov's Shen shell:  python judge.py ../runs/frontend-raw.json

The page's history comes from screen readings only. When a reply (or failure)
reaches the page, every response command of that request is tried against the
screen; the page "said" whichever one its model admits. Success carries the
count on screen, never the backend's. If none fits, the case is refused. If
several fit, the history is judged once per choice and must agree.

The recorder is still the only source for both sides. It assigns each request
its key (HTTP carries none). The page's "pending" key is the latest sent key
while the button looks disabled. Row keys, row order and effect order are filled
in as in the backend adapter.
"""

import itertools
import json
import re
import sys
from pathlib import Path

from capcov.operations.linked import allowed, check_link
from capcov.operations.system import certify, evaluate

HERE = Path(__file__).parent
UI = (HERE / "ui.ops").read_text()
BACKEND = (HERE / "backend.ops").read_text()
LINK = json.loads((HERE / "link.json").read_text())
SLUG, AUTHOR = "a1", "ann"
FIELDS = ("count", "doubt", "favorited", "pending", "route")  # effect order
VIEWERS = {"anonymousClick": "", "anonymousReadsFavorited": "", "author": "ann"}


def row(table, key, **fields):
    return {"table": table, "key": key, "fields": fields}


def page(viewer, favorited="no", count="0", route="article", pending="", doubt="no"):
    return [row("page", "p", viewer=viewer, author=AUTHOR, slug=SLUG, favorited=favorited,
                count=count, route=route, pending=pending, doubt=doubt)]


def seen_page(ui, previous, waiting):
    """The page state the browser showed; hidden fields keep their last value."""
    fields = dict(previous[0]["fields"])
    if ui["path"] == "/register":
        fields["route"] = "register"
    if ui["buttons"]:
        button = ui["buttons"][0]
        assert all(b["filled"] == button["filled"] for b in ui["buttons"])
        fields["favorited"] = "yes" if button["filled"] else "no"
        fields["count"] = re.search(r"\((\d+)\)", button["text"]).group(1)
        fields["pending"] = waiting if button["disabledClass"] else ""
    # The app has no "not sure" marker; any error list would be one.
    fields["doubt"] = "yes" if ui.get("errors") else "no"
    return [row("page", "p", **fields)]


def puts(before, after):
    old, new = before[0]["fields"], after[0]["fields"]
    return [["put", "page", "p", name, new[name]] for name in FIELDS if old[name] != new[name]]


def case(command, args, state, after, effects, reply=None, outcome="committed"):
    observed = {"state": after, "effects": effects}
    if reply is not None:
        observed["reply"] = reply
    return {"command": command, "args": args, "state": state, "outcome": outcome, "observed": observed}


def fits(candidate):
    return evaluate(UI, [candidate])["results"][0]["observed_matches"] is True


def backend_state(snapshot, keys):
    state = [row("user", u, name=u) for u in ("ann", "bob", "cat")]
    state.append(row("article", SLUG, author=AUTHOR, favorites=str(snapshot["count"]), title="title-a1"))
    rows = [row("favorite", keys.setdefault(u, "f-" + u), article=SLUG, user=u) for u in snapshot["favorited"]]
    return state + sorted(rows, key=lambda r: list(keys).index(r["fields"]["user"]))


class History:
    def __init__(self, run):
        self.run, self.viewer = run, VIEWERS.get(run["scenario"], "bob")
        # Each caller entry is a list of alternative cases; usually one.
        self.cases, self.order, self.keys = {"caller": [], "callee": []}, [], {}
        self.page, self.surprises = None, []

    def add(self, side, *alternatives):
        self.order.append([side, len(self.cases[side])])
        self.cases[side].append(list(alternatives) if side == "caller" else alternatives[0])

    def build(self):
        events = self.run["events"]
        first = next(e for e in events if e["kind"] == "ui")
        blank = page(self.viewer)
        self.page = seen_page(first, blank, "")
        if first["buttons"]:
            shown = self.page[0]["fields"]
            self.add("caller", case("open", {"viewer": self.viewer, "favorited": shown["favorited"],
                     "count": shown["count"]}, blank, self.page, puts(blank, self.page)))
        verbs, latest, click, delivery = {}, "", None, None
        for e in events[events.index(first) + 1:]:
            kind = e["kind"]
            if kind == "click":
                assert click is None and delivery is None, "unread screen"
                click = e["key"]
            elif kind == "request":
                verbs[e["key"]] = "favorite" if e["method"] == "POST" else "unfavorite"
            elif kind == "served":
                self.serve(e, e["key"], verbs[e["key"]])
            elif kind == "delivered":
                assert delivery is None, "two deliveries between screen readings"
                delivery = e["key"]
            elif kind == "ui" and click is not None:
                sent = click in verbs
                if sent:
                    latest = click
                after = seen_page(e, self.page, latest if sent else self.page[0]["fields"]["pending"])
                effects = puts(self.page, after)
                if sent:
                    effects.append(["emit", verbs[click] + "-requested", click])
                # A click the page ignored (nothing sent, nothing changed) was refused.
                self.add("caller", case("click", {"viewer": self.viewer, "slug": SLUG, "request": click},
                         self.page, after, effects, outcome="committed" if effects else "rejected"))
                self.page, click = after, None
            elif kind == "ui" and delivery is not None:
                after = seen_page(e, self.page, latest)
                self.respond(delivery, verbs[delivery], after)
                self.page, delivery = after, None
            elif kind == "ui":
                after = seen_page(e, self.page, latest)
                if after != self.page:
                    self.surprises.append({"at": e["at"], "now": after[0]["fields"]})
        assert click is None and delivery is None, "history ends before the screen was read"
        return self

    def respond(self, key, verb, after):
        prefix = "" if verb == "favorite" else "un-"
        success = "favorited" if verb == "favorite" else "unfavorited"
        effects = puts(self.page, after)
        candidates = [case(success, {"request": key, "count": after[0]["fields"]["count"]},
                           self.page, after, effects)]
        candidates += [case(prefix + name, {"request": key}, self.page, after, effects)
                       for name in ("failed", "unsure")]
        admitted = [c for c in candidates if fits(c)]
        self.add("caller", *(admitted or candidates[:1]))

    def serve(self, e, key, verb):
        assert e["status"] == 200, e
        before = backend_state(e["before"], self.keys)
        fresh = [u for u in e["after"]["favorited"] if u not in e["before"]["favorited"]]
        for user in fresh:
            self.keys[user] = key if user == self.viewer else "unplanned-" + user
        after = backend_state(e["after"], self.keys)
        old = {r["key"]: r for r in before}
        new = {r["key"]: r for r in after}
        effects = [["delete", "favorite", k] for k in old if k not in new]
        effects += [["create", "favorite", k, [["article", SLUG], ["user", new[k]["fields"]["user"]]]]
                    for k in new if k not in old]
        if e["before"]["count"] != e["after"]["count"]:
            effects.append(["put", "article", SLUG, "favorites", str(e["after"]["count"])])
        reply, nonce = e["reply"], self.run["nonce"]
        parts = [["reply-value", "title", reply["title"].removesuffix(" " + nonce)],
                 ["reply-value", "author", reply["author"].removesuffix(nonce)],
                 ["reply-value", "favorites", str(reply["count"])],
                 ["reply-rows", "favorited",
                  [[self.viewer, [["user", self.viewer]]]] if reply["favorited"] else []]]
        args = {"viewer": self.viewer, "slug": SLUG, "request": key}
        if verb == "favorite":
            args["mark"] = key
        self.add("callee", case(verb, args, before, after, effects, parts))


def judge(history):
    """Judge every combination of admitted responses; they must agree."""
    callee = certify(BACKEND, history.cases["callee"]) if history.cases["callee"] else None
    reports = []
    for chosen in itertools.product(*history.cases["caller"]):
        caller = certify(UI, list(chosen))
        report = check_link(UI, BACKEND, LINK, caller, callee, history.order)
        reports.append((list(chosen), caller, callee, report))
    verdicts = {r[3]["verdict"] for r in reports}
    chosen, caller, callee, report = reports[0]
    verdict = verdicts.pop() if len(verdicts) == 1 else "unresolved"
    cases, refused = [], []
    certificates = {"caller": caller, "callee": callee}
    for side, i in history.order:
        result = certificates[side]["evaluation"]["results"][i]
        done = chosen[i] if side == "caller" else history.cases[side][i]
        cases.append([side, done["command"], result["observed_matches"]])
        if not result["observed_matches"]:
            refused.append({"case": [side, i, done["command"]], "observed": done["observed"],
                            "admissible": result["admissible"]})
    return {"verdict": verdict, "choices": len(reports), "cases": cases, "refused": refused,
            "mismatches": report["mismatches"], "unresolved": report["unresolved"],
            "unexplained_screen_changes": history.surprises}


def main():
    out = []
    for run in json.loads(Path(sys.argv[1]).read_text()):
        name = f"{run['backend']} {run['scenario']}"
        assert "error" not in run, (name, run["error"])
        if run["scenario"] == "author":
            ui = next(e for e in run["events"] if e["kind"] == "ui")
            call = {"command": "click", "args": {"viewer": AUTHOR, "slug": SLUG, "request": "r1"}}
            answer = allowed(UI, page(AUTHOR), [call])
            out.append({"run": name, "model_allows_click": bool(answer["allowed"]),
                        "buttons_shown": len(ui["buttons"])})
            print(name, "model allows click:", bool(answer["allowed"]), "| buttons shown:", len(ui["buttons"]))
            continue
        result = {"run": name, **judge(History(run).build())}
        out.append(result)
        refused = sum(not ok for _, _, ok in result["cases"])
        reasons = sorted({f["reason"] for f in result["mismatches"] or result["unresolved"]})
        responses = [c for s, c, _ in result["cases"] if s == "caller" and c not in ("open", "click")]
        print(f"{name}: {result['verdict']} | refused cases {refused} | page said {responses} | {reasons}")
        if result["unexplained_screen_changes"]:
            print("    screen changed with no cause:", result["unexplained_screen_changes"])
    Path(sys.argv[1]).with_suffix(".judged.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
