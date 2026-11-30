"""Turn the browser recording into capcov histories and judge them.

Run inside capcov's Shen shell:  python judge.py ../runs/frontend-raw.json

The recorder is the only source for both sides, so they are not independent
observations. It assigns each request its key (HTTP carries none). The page's
"pending" key is the latest key it assigned while the button looks disabled.
Row keys, row order and effect order are filled in as in the backend adapter.
"""

import json
import re
import sys
from pathlib import Path

from capcov.operations.linked import allowed, check_link
from capcov.operations.system import certify

HERE = Path(__file__).parent
UI = (HERE / "ui.ops").read_text()
BACKEND = (HERE / "backend.ops").read_text()
LINK = json.loads((HERE / "link.json").read_text())
SLUG, AUTHOR = "a1", "ann"
VIEWERS = {"toggle": "bob", "anonymousClick": "", "anonymousReadsFavorited": "",
           "author": "ann", "countMovedElsewhere": "bob", "doubleClick": "bob"}


def row(table, key, **fields):
    return {"table": table, "key": key, "fields": fields}


def page(viewer, favorited="no", count="0", route="article", pending=""):
    return [row("page", "p", viewer=viewer, author=AUTHOR, slug=SLUG, favorited=favorited,
                count=count, route=route, pending=pending)]


def seen_page(ui, viewer, previous, key):
    """The page state the browser showed; hidden fields keep their last value."""
    fields = dict(previous[0]["fields"])
    if ui["path"] == "/register":
        fields["route"] = "register"
    if ui["buttons"]:
        button = ui["buttons"][0]
        assert all(b["filled"] == button["filled"] for b in ui["buttons"])
        fields["favorited"] = "yes" if button["filled"] else "no"
        fields["count"] = re.search(r"\((\d+)\)", button["text"]).group(1)
        fields["pending"] = key if button["disabledClass"] else ""
    return [row("page", "p", **fields)]


def puts(before, after):
    old, new = before[0]["fields"], after[0]["fields"]
    return [["put", "page", "p", name, new[name]]
            for name in ("count", "favorited", "pending", "route") if old[name] != new[name]]


def backend_state(snapshot, keys):
    state = [row("user", u, name=u) for u in ("ann", "bob", "cat")]
    state.append(row("article", SLUG, author=AUTHOR, favorites=str(snapshot["count"]), title="title-a1"))
    rows = [row("favorite", keys.setdefault(u, "f-" + u), article=SLUG, user=u) for u in snapshot["favorited"]]
    return state + sorted(rows, key=lambda r: list(keys).index(r["fields"]["user"]))


class History:
    def __init__(self, run):
        self.run, self.viewer = run, VIEWERS[run["scenario"]]
        self.cases, self.order, self.keys = {"caller": [], "callee": []}, [], {}
        self.page = None

    def add(self, side, command, args, state, after, effects, reply=None):
        observed = {"state": after, "effects": effects}
        if reply is not None:
            observed["reply"] = reply
        self.order.append([side, len(self.cases[side])])
        # A click the page ignored (nothing sent, nothing changed) was refused.
        outcome = "rejected" if command == "click" and not effects else "committed"
        self.cases[side].append({"command": command, "args": args, "state": state,
                                 "outcome": outcome, "observed": observed})

    def build(self):
        events = self.run["events"]
        first = next(e for e in events if e["kind"] == "ui")
        blank = page(self.viewer)
        loaded = seen_page(first, self.viewer, blank, "")
        shown = loaded[0]["fields"]
        if first["buttons"]:
            self.add("caller", "open", {"viewer": self.viewer, "favorited": shown["favorited"],
                     "count": shown["count"]}, blank, loaded, puts(blank, loaded))
        self.page = loaded
        sent, served, index = [], [], 0
        clicks = 0
        while index < len(events):
            e = events[index]
            index += 1
            if e["kind"] == "click":
                clicks += 1
                key = f"r{clicks}"
                # everything up to the next screen reading belongs to this click
                request = None
                while events[index]["kind"] != "ui":
                    if events[index]["kind"] == "request":
                        request = events[index]
                    if events[index]["kind"] == "served":
                        break
                    index += 1
                if request:
                    verb = "favorite" if request["method"] == "POST" else "unfavorite"
                    sent.append((key, verb))
                if events[index]["kind"] == "served":
                    # answered at once: the next screen shows click and response together
                    after = [row("page", "p", **{**self.page[0]["fields"], "pending": key})]
                    effects = puts(self.page, after) + [["emit", verb + "-requested", key]]
                else:
                    # only a request that was sent can be the pending one
                    waiting = key if request else self.page[0]["fields"]["pending"]
                    after = seen_page(events[index], self.viewer, self.page, waiting)
                    effects = puts(self.page, after)
                    if request:
                        effects.append(["emit", verb + "-requested", key])
                    index += 1
                self.add("caller", "click", {"viewer": self.viewer, "slug": SLUG, "request": key},
                         self.page, after, effects)
                self.page = after
            elif e["kind"] == "served":
                key, verb = sent[len(served)]
                served.append(key)
                self.serve(e, key, verb)
                ui = events[index]
                assert ui["kind"] == "ui", ui
                index += 1
                after = seen_page(ui, self.viewer, self.page, sent[-1][0])
                command = "favorited" if verb == "favorite" else "unfavorited"
                self.add("caller", command, {"request": key, "count": str(e["reply"]["count"])},
                         self.page, after, puts(self.page, after))
                self.page = after
        return self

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
        reply = e["reply"]
        nonce = self.run["nonce"]
        parts = [["reply-value", "title", reply["title"].removesuffix(" " + nonce)],
                 ["reply-value", "author", reply["author"].removesuffix(nonce)],
                 ["reply-value", "favorites", str(reply["count"])],
                 ["reply-rows", "favorited",
                  [[self.viewer, [["user", self.viewer]]]] if reply["favorited"] else []]]
        args = {"viewer": self.viewer, "slug": SLUG, "request": key}
        if verb == "favorite":
            args["mark"] = key
        self.add("callee", verb, args, before, after, effects, parts)


def main():
    out = []
    for run in json.loads(Path(sys.argv[1]).read_text()):
        name = f"{run['backend']} {run['scenario']}"
        assert "error" not in run, run["error"]
        if run["scenario"] == "author":
            ui = next(e for e in run["events"] if e["kind"] == "ui")
            call = {"command": "click", "args": {"viewer": AUTHOR, "slug": SLUG, "request": "r1"}}
            answer = allowed(UI, page(AUTHOR), [call])
            out.append({"run": name, "model_allows_click": bool(answer["allowed"]),
                        "buttons_shown": len(ui["buttons"])})
            print(name, "model allows click:", bool(answer["allowed"]), "| buttons shown:", len(ui["buttons"]))
            continue
        history = History(run).build()
        certificates = {side: certify(source, history.cases[side]) if history.cases[side] else None
                        for side, source in (("caller", UI), ("callee", BACKEND))}
        report = check_link(UI, BACKEND, LINK, certificates["caller"], certificates["callee"], history.order)
        cases, refused = [], []
        for side, i in history.order:
            result = certificates[side]["evaluation"]["results"][i]
            case = history.cases[side][i]
            cases.append([side, case["command"], result["observed_matches"]])
            if not result["observed_matches"]:
                refused.append({"case": [side, i, case["command"]], "observed": case["observed"],
                                "admissible": result["admissible"]})
        out.append({"run": name, "verdict": report["verdict"], "cases": cases,
                    "mismatches": report["mismatches"], "unresolved": report["unresolved"], "refused": refused})
        print(f"{name}: {report['verdict']}")
        for side, command, ok in cases:
            print(f"    {'ok ' if ok else 'NO '} {side:6} {command}")
        for finding in report["mismatches"] + report["unresolved"]:
            print("    ->", json.dumps(finding)[:160])
    Path(sys.argv[1]).with_suffix(".judged.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
