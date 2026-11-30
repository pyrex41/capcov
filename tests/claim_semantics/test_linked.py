"""Interface queries and linked histories (docs/replies-and-linked-models.md).

Each history's observations are what the models in play would produce; a
mutated model stands for a defective implementation, so the single-case checks
pass and only the rule relating the two sides can catch it.
"""

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from capcov.operations import OperationError
from capcov.operations.linked import allowed, check_link
from capcov.operations.system import certify, digest, evaluate, json_state

FIXTURE = Path(__file__).parent / "fixtures/linked"
CLIENT = (FIXTURE / "client.ops").read_text()
SERVICE = (FIXTURE / "service.ops").read_text()
LINK = json.loads((FIXTURE / "link.json").read_text())
NATIVE = bool(shutil.which("bifrost") and os.environ.get("BIFROST_SHEN_GO"))
if os.environ.get("CAPCOV_SHEN_REQUIRED") and not NATIVE:
    raise RuntimeError("linked history tests require native Shen")


def row(t, k, **fields):
    return {"table": t, "key": k, "fields": fields}


SCREEN = [row("view", "screen", title="old", status="idle", request="", wanted="")]
NOTE = [row("note", "a", title="old")]
SAVE = ("save", {"request": "r", "title": "new"})
RETRY = ("retry", {"request": "r", "title": "new"})
RENAME = ("rename", {"id": "a", "title": "new", "request": "r"})
RENAMED = ("renamed", {"request": "r", "title": "new"})
UNSURE = ("unsure", {"request": "r"})


class History:
    """Run cases in order, each side continuing from its observed state."""

    def __init__(self, client=CLIENT, service=SERVICE):
        self.sources = {"caller": client, "callee": service}
        self.states = {"caller": SCREEN, "callee": NOTE}
        self.cases = {"caller": [], "callee": []}
        self.order = []

    def add(self, side, call, outcome="committed", applied=True):
        command, args = call
        request = dict(
            command=command,
            args=dict(args),
            state=copy.deepcopy(self.states[side]),
            outcome=outcome,
        )
        result = evaluate(self.sources[side], [request])["results"][0]
        # applied picks, for a lost or definite outcome, what really happened.
        alternative = result["admissible"][-1 if applied else 0]
        observed = {"state": json_state(alternative[1]), "effects": alternative[2]}
        if len(alternative) == 5:
            observed["reply"] = alternative[4]
        request["observed"] = observed
        self.states[side] = observed["state"]
        self.order.append([side, len(self.cases[side])])
        self.cases[side].append(request)
        return self

    def certificates(self):
        return {
            side: certify(self.sources[side], cases) if cases else None
            for side, cases in self.cases.items()
        }

    def check(self, link=LINK, order=None):
        certificates = self.certificates()
        return check_link(
            self.sources["caller"],
            self.sources["callee"],
            link,
            certificates["caller"],
            certificates["callee"],
            self.order if order is None else order,
        )


def reasons(report, kind="mismatches"):
    return [finding["reason"] for finding in report[kind]]


def saved():
    return (
        History()
        .add("caller", SAVE)
        .add("callee", RENAME)
        .add("caller", RENAMED)
    )


@unittest.skipUnless(NATIVE, "real pinned Shen runtime required")
class LinkedHistoryTests(unittest.TestCase):
    def expect(self, history, verdict, reason=None, **kwargs):
        report = history.check(**kwargs)
        self.assertEqual(report["verdict"], verdict, report)
        if reason:
            kind = "mismatches" if verdict == "mismatch" else "unresolved"
            self.assertIn(reason, reasons(report, kind))
        return report

    def test_interface_allows_by_precondition_and_shows_by_reply(self):
        calls = [
            {"command": SAVE[0], "args": SAVE[1]},
            {"command": RETRY[0], "args": RETRY[1]},
        ]
        idle = allowed(CLIENT, SCREEN, calls)
        self.assertEqual(
            [c["command"] for c in idle["allowed"]], ["save"], idle
        )
        self.assertEqual([c["command"] for c in idle["refused"]], ["retry"])
        history = History().add("caller", SAVE)
        saving = allowed(CLIENT, history.states["caller"], calls)
        self.assertEqual(saving["allowed"], [])
        shown = evaluate(
            CLIENT,
            [{"command": "show", "args": {}, "state": history.states["caller"],
              "outcome": "committed"}],
        )["results"][0]["transition"][4]
        self.assertEqual(
            shown,
            [["reply-value", "title", "old"], ["reply-value", "status", "saving"]],
        )
        broken = allowed(CLIENT, [], calls[:1])
        self.assertEqual(broken["unresolved"][0]["error"], "lookup-row-missing")
        with self.assertRaisesRegex(OperationError, "precondition"):
            allowed(
                SERVICE.replace('"request-conflict"', '"precondition"'), NOTE, []
            )

    def test_a_save_that_lands_matches(self):
        report = self.expect(saved(), "matches")
        self.assertEqual(report["assumptions"][0], "sequential-history-v1")

    def test_lost_response_then_retry_matches_without_a_second_commit(self):
        history = (
            History()
            .add("caller", SAVE)
            .add("callee", RENAME, "unknown")
            .add("caller", UNSURE)
            .add("caller", RETRY)
            .add("callee", RENAME)
            .add("caller", RENAMED)
        )
        self.expect(history, "matches")

    def test_a_service_that_commits_a_retry_again_is_a_duplicate(self):
        again = SERVICE.replace(
            '[[named "same" [require "request-conflict"',
            '[[named "again" [update "note" [argument "id"] "title" [argument "title"]]]\n'
            '      [named "same" [require "request-conflict"',
        )
        self.assertNotEqual(again, SERVICE)
        history = (
            History(service=again)
            .add("caller", SAVE)
            .add("callee", RENAME, "unknown")
            .add("caller", UNSURE)
            .add("caller", RETRY)
            .add("callee", RENAME)
            .add("caller", RENAMED)
        )
        self.expect(history, "mismatch", "duplicate commit for one request")

    def test_what_the_caller_is_told_must_have_happened(self):
        changed = History().add("caller", SAVE).add("callee", RENAME)
        changed.add("caller", ("renamed", {"request": "r", "title": "other"}))
        self.expect(changed, "mismatch", "response values differ from the invocation")

        refused = History().add("caller", SAVE)
        refused.add("callee", ("rename", dict(RENAME[1])), "aborted", applied=False)
        refused.add("caller", RENAMED)
        self.expect(refused, "mismatch", "response arm differs from what happened")

        nothing = History().add("caller", SAVE).add("caller", RENAMED)
        self.expect(
            nothing, "unresolved", "definite response with no observed invocation"
        )

        guessed = (
            History()
            .add("caller", SAVE)
            .add("callee", RENAME, "unknown")
            .add("caller", RENAMED)
        )
        self.expect(guessed, "unresolved", "definite response to an unobserved outcome")

    def lost(self):
        return (
            History()
            .add("caller", SAVE)
            .add("callee", RENAME, "unknown")
            .add("caller", UNSURE)
            .add("caller", RETRY)
        )

    def test_a_response_the_caller_did_not_take_in_does_not_answer(self):
        history = History().add("caller", SAVE).add("callee", RENAME)
        history.add("caller", RENAMED, "unknown", applied=False)
        report = self.expect(
            history, "unresolved", "invocation has no observed response"
        )
        # It ran and counted for nothing; it was not refused by the model.
        self.assertNotIn("unaccepted_response_event", report["unresolved"][-1])
        refused = History().add("caller", SAVE).add("callee", RENAME)
        refused.add("caller", RENAMED)
        # What the caller showed is not what its model admits for that response.
        refused.cases["caller"][-1]["observed"]["effects"] = [
            ["emit", "telemetry", "r"]
        ]
        report = self.expect(
            refused, "mismatch", "observation is not admitted by the model"
        )
        self.assertEqual(
            [
                (f["reason"], f.get("unaccepted_response_event"))
                for f in report["unresolved"]
            ],
            [("invocation has no observed response", 2)],
        )
        applied = History().add("caller", SAVE).add("callee", RENAME)
        applied.add("caller", RENAMED, "unknown", applied=True)
        self.expect(applied, "matches")
        # One the caller's model refused is not judged at all.
        stray = saved()
        stray.add("caller", ("renamed", {"request": "zz", "title": "new"}), "rejected")
        self.expect(stray, "matches")

    def test_a_later_attempt_cannot_deny_an_earlier_commit(self):
        history = self.lost().add("callee", RENAME, "aborted", applied=False)
        history.add("caller", ("failed", {"request": "r"}))
        self.expect(history, "mismatch", "response denies an earlier commit")
        unjudged = self.lost()
        unjudged.cases["callee"][0].pop("observed")
        unjudged.add("callee", RENAME, "aborted", applied=False)
        unjudged.add("caller", ("failed", {"request": "r"}))
        report = unjudged.check()
        self.assertIn(
            "an earlier attempt may have committed", reasons(report, "unresolved")
        )

    def test_one_invocation_is_answered_once(self):
        history = saved().add("caller", RENAMED)
        self.expect(history, "mismatch", "a second response to one invocation")

    def test_a_retry_that_was_not_observed_is_open_not_wrong(self):
        history = (
            History()
            .add("caller", SAVE)
            .add("callee", RENAME, "aborted", applied=False)
            .add("caller", ("failed", {"request": "r"}))
            .add("caller", RETRY)
            .add("caller", RENAMED)
        )
        report = self.expect(
            history, "unresolved", "definite response with no observed invocation"
        )
        self.assertEqual(report["mismatches"], [])

    def test_after_an_unseen_request_a_disagreement_is_open(self):
        history = (
            History()
            .add("caller", SAVE)
            .add("callee", RENAME, "aborted", applied=False)
            .add("caller", ("failed", {"request": "r"}))
            .add("caller", RETRY)
            .add("caller", RENAMED)
        )
        # The retry was made but not observed, and its invocation not recorded.
        history.cases["caller"][2].pop("observed")
        report = history.check()
        self.assertEqual(report["mismatches"], [], report)
        self.assertIn(
            "response arm differs from what happened", reasons(report, "unresolved")
        )

    def test_a_response_to_a_request_never_made(self):
        stray = ("unsure", {"request": ""})
        history = History().add("caller", stray)
        self.expect(history, "mismatch", "response to a request never made")
        unseen = History().add("caller", SAVE).add("caller", ("unsure", {"request": "r"}))
        unseen.cases["caller"][0].pop("observed")
        self.expect(unseen, "unresolved", "response to a request never made")

    def test_both_models_are_judged_even_without_cases(self):
        history = History().add("caller", SAVE)
        for service in (
            '[system "x"]',
            SERVICE.replace('[exists "receipt" [argument "request"]]\n   [reply',
                            '[exists "absent" [argument "request"]]\n   [reply'),
        ):
            self.assertNotEqual(service, SERVICE)
            history.sources["callee"] = service
            with self.assertRaises(OperationError):
                history.check()

    def test_a_refusal_carries_its_label(self):
        def refused(why):
            # The service refuses an empty title; the caller must hear why.
            history = History().add("caller", ("save", {"request": "r", "title": ""}))
            history.add(
                "callee", ("rename", dict(RENAME[1], title="")), "rejected", False
            )
            return history.add("caller", ("refused", {"request": "r", "why": why}))

        self.expect(refused("precondition"), "matches")
        self.expect(
            refused("other"), "mismatch", "response values differ from the invocation"
        )

    def test_retries_and_commands_stay_as_declared(self):
        changed = self.lost()
        changed.add("callee", ("rename", dict(RENAME[1], title="x")), "rejected", False)
        report = changed.check()
        self.assertIn("a retry changed the request", reasons(report))
        extra = SERVICE.replace(
            '[command "rename"',
            '[command "peek" [] [yes] [] [yes]]\n  [command "rename"',
        )
        history = History(service=extra).add("callee", ("peek", {}))
        self.expect(history, "mismatch", "invocation of a command no link names")

    def test_first_states_are_named_in_the_report(self):
        report = saved().check()
        self.assertIn("declared-initial-state-v1", report["assumptions"])
        self.assertEqual(
            report["initial"], {"caller": digest(SCREEN), "callee": digest(NOTE)}
        )

    def test_the_link_is_checked_against_both_models(self):
        for edit in (
            lambda r: r.update(emit="never-published"),
            lambda r: r.update(command="absent"),
            lambda r: r["args"].pop("title"),
            lambda r: r["args"].update(title={"argument": "absent"}),
            lambda r: r["responses"]["ok"].update(command="absent"),
            lambda r: r["responses"]["ok"].update(args={"title": {"reply": "absent"}}),
        ):
            declaration = copy.deepcopy(LINK)
            edit(declaration["requests"][0])
            with self.assertRaisesRegex(OperationError, "invalid link"):
                saved().check(link=declaration)

    def test_invocations_must_come_from_the_declared_request(self):
        orphan = History().add("callee", RENAME)
        self.expect(
            orphan, "mismatch", "invocation no earlier caller request accounts for"
        )
        other = History().add("caller", SAVE)
        other.add("callee", ("rename", dict(RENAME[1], title="not-asked")))
        self.expect(other, "mismatch", "invocation arguments differ from the request")
        noisy = CLIENT.replace(
            '[named "ask" [publish "rename-requested" [argument "request"]]]]\n   [yes]]\n  [command "retry"',
            '[named "ask" [publish "rename-requested" [argument "request"]]]\n'
            '    [named "log" [publish "telemetry" [argument "request"]]]]\n   [yes]]\n  [command "retry"',
        )
        self.assertNotEqual(noisy, CLIENT)
        history = History(client=noisy).add("caller", SAVE)
        self.expect(history, "mismatch", "caller effect no link names")

    def test_missing_observations_leave_the_history_open(self):
        dropped = History().add("caller", SAVE).add("caller", UNSURE)
        self.expect(dropped, "unresolved", "request has no observed invocation")
        unanswered = History().add("caller", SAVE).add("callee", RENAME)
        self.expect(unanswered, "unresolved", "invocation has no observed response")
        silent = saved()
        silent.cases["callee"][0].pop("observed")
        self.expect(silent, "unresolved", "no observation to judge")
        gap = saved().add("caller", ("show", {}))
        gap.states["caller"] = SCREEN
        gap.add("caller", ("show", {}))
        self.expect(
            gap, "unresolved", "state does not continue from the previous case"
        )
        self.expect(History(), "unresolved", "empty history")
        # An unobserved caller case may have made the request the callee served.
        unseen = History().add("caller", SAVE).add("callee", RENAME)
        unseen.cases["caller"][0].pop("observed")
        self.expect(
            unseen, "unresolved", "invocation no earlier caller request accounts for"
        )

    def test_a_case_its_own_model_refuses_is_a_mismatch(self):
        history = saved()
        history.cases["callee"][0]["observed"]["reply"] = []
        self.expect(history, "mismatch", "observation is not admitted by the model")

    def test_order_and_declaration_are_validated(self):
        history = saved()
        with self.assertRaisesRegex(OperationError, "exactly once"):
            history.check(order=history.order[:-1])
        with self.assertRaisesRegex(OperationError, "certificate order"):
            history.check(order=[history.order[2], *history.order[:2]])
        for edit in (
            lambda d: d["requests"][0]["responses"].pop("info"),
            lambda d: d["requests"][0]["responses"]["info"].update(
                args={"title": {"reply": "title"}}
            ),
            lambda d: d["requests"][0]["responses"]["info"].update(command="renamed"),
            lambda d: d["requests"].append(copy.deepcopy(d["requests"][0])),
        ):
            declaration = copy.deepcopy(LINK)
            edit(declaration)
            with self.assertRaisesRegex(OperationError, "invalid link"):
                history.check(link=declaration)

    def test_command_line_reports_the_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            for verdict, code, history in (
                ("matches", 0, saved()),
                ("mismatch", 1, History().add("callee", RENAME)),
                ("unresolved", 2, History().add("caller", SAVE)),
            ):
                payload = Path(tmp) / "history.json"
                payload.write_text(
                    json.dumps(
                        dict(history.certificates(), link=LINK, order=history.order)
                    )
                )
                done = subprocess.run(
                    [sys.executable, "-m", "capcov", "system", "link",
                     "--spec", str(FIXTURE / "client.ops"),
                     "--other", str(FIXTURE / "service.ops"),
                     "--input", str(payload)],
                    capture_output=True, text=True, timeout=180,
                )
                self.assertEqual(done.returncode, code, done.stderr)
                self.assertIn(f'"verdict": "{verdict}"', done.stdout)


if __name__ == "__main__":
    unittest.main()
