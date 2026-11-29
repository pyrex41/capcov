"""Command replies (docs/replies-and-linked-models.md, section 1).

Expected values are written by hand, not taken from the evaluator.
"""

import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from capcov.operations import OperationError
from capcov.operations.compiler import model
from capcov.operations.scenarios import run_scenario
from capcov.operations.system import (
    certify,
    compare_models,
    evaluate,
    explore,
    recheck,
    run_adapter,
)

NATIVE = bool(shutil.which("bifrost") and os.environ.get("BIFROST_SHEN_GO"))
if os.environ.get("CAPCOV_SHEN_REQUIRED") and not NATIVE:
    raise RuntimeError("reply tests require native Shen")

# rename returns the new and previous title; list returns an owner's notes.
NOTES = """[system "notes"
 [[table "note" ["owner" "title"] [] []]]
 [[command "rename" ["id" "title"] [exists "note" [argument "id"]]
    [[named "set" [update "note" [argument "id"] "title" [argument "title"]]]]
    [yes]
    [reply [reply-value "title" [lookup "note" [argument "id"] "title"]]
           [reply-value "previous" [before [lookup "note" [argument "id"] "title"]]]]]
  [command "list" ["owner"] [yes] [] [yes]
    [reply [reply-rows "notes" "note" [equal [row-field "owner"] [argument "owner"]]
             [["title" [row-field "title"]]]]]]
  [command "broken" ["id"] [yes] [] [yes]
    [reply [reply-value "title" [lookup "note" [argument "id"] "title"]]]]
  [command "touch" ["id"] [exists "note" [argument "id"]] [] [yes]]]
 []]"""


def note(key, owner, title):
    return {"table": "note", "key": key, "fields": {"owner": owner, "title": title}}


# State order deliberately differs from key order.
STATE = [note("b", "u", "second"), note("a", "u", "first"), note("c", "v", "other")]
RENAMED = [note("b", "u", "second"), note("a", "u", "new"), note("c", "v", "other")]
RENAME_REPLY = [["reply-value", "title", "new"], ["reply-value", "previous", "first"]]
LIST_REPLY = [
    [
        "reply-rows",
        "notes",
        [["a", [["title", "first"]]], ["b", [["title", "second"]]]],
    ]
]
PUT = [["put", "note", "a", "title", "new"]]


def rename(outcome="committed", **extra):
    return dict(
        command="rename",
        args={"id": "a", "title": "new"},
        state=copy.deepcopy(STATE),
        outcome=outcome,
        **extra,
    )


def seen(state, effects, reply=None):
    observation = {"state": state, "effects": effects}
    if reply is not None:
        observation["reply"] = reply
    return observation


@unittest.skipUnless(NATIVE, "real pinned Shen runtime required")
class ReplyTests(unittest.TestCase):
    def test_replies_are_evaluated_on_the_final_state_and_ordered_by_key(self):
        listing = {
            "command": "list",
            "args": {"owner": "u"},
            "state": STATE,
            "outcome": "committed",
        }
        results = evaluate(NOTES, [rename(), listing])["results"]
        self.assertEqual(results[0]["transition"][4], RENAME_REPLY)
        self.assertEqual(results[1]["transition"][4], LIST_REPLY)
        self.assertEqual(results[0]["admissible"], [results[0]["transition"]])

    def test_a_reply_is_required_when_received_and_absent_when_lost(self):
        wrong = [["reply-value", "title", "new"], ["reply-value", "previous", "x"]]
        cases = [
            # outcome, observation, matches
            ("committed", seen(RENAMED, PUT, RENAME_REPLY), True),
            ("committed", seen(RENAMED, PUT), False),
            ("committed", seen(RENAMED, PUT, wrong), False),
            ("committed", seen(RENAMED, PUT, RENAME_REPLY[::-1]), False),
            ("unknown", seen(RENAMED, PUT), True),
            ("unknown", seen(STATE, []), True),
            ("unknown", seen(RENAMED, PUT, RENAME_REPLY), False),
            ("aborted", seen(STATE, []), True),
            ("aborted", seen(STATE, [], RENAME_REPLY), False),
        ]
        results = evaluate(
            NOTES, [rename(o, observed=obs) for o, obs, _ in cases]
        )["results"]
        self.assertEqual(
            [r["observed_matches"] for r in results], [m for _, _, m in cases]
        )
        # A lost response admits states without a reply.
        self.assertEqual([len(a) for a in results[4]["admissible"]], [4, 4])

    def test_identified_effects_and_traces_still_work_with_a_reply(self):
        plain = evaluate(NOTES, [rename()])["results"][0]["transition"]
        trace = {
            "state": RENAMED,
            "effects": PUT,
            "steps": [{"name": "set", "effects": PUT}],
        }
        record = [["effect", "i", "i/body", PUT[0]]]
        results = evaluate(
            NOTES,
            [
                rename(trace=trace),
                rename(
                    ["ok"],
                    invocation="i",
                    observed=seen(RENAMED, record, RENAME_REPLY),
                ),
            ],
        )["results"]
        self.assertEqual(results[0]["trace_valid"], True)
        self.assertEqual(results[0]["transition"], plain)
        self.assertEqual(results[1]["observed_matches"], True)

    def test_commands_without_a_reply_keep_the_four_part_result(self):
        touch = {
            "command": "touch",
            "args": {"id": "a"},
            "state": STATE,
            "outcome": "committed",
        }
        self.assertEqual(
            len(evaluate(NOTES, [touch])["results"][0]["transition"]), 4
        )
        with_reply = evaluate(
            NOTES, [dict(touch, observed=seen(STATE, [], []))]
        )["results"][0]
        self.assertFalse(with_reply["observed_matches"])

    def test_a_reply_error_is_an_error_of_the_command(self):
        broken = {
            "command": "broken",
            "args": {"id": "absent"},
            "state": STATE,
            "outcome": "committed",
        }
        results = evaluate(NOTES, [broken, rename()], case_errors=True)["results"]
        self.assertEqual(results[0]["error"], "lookup-row-missing")
        self.assertEqual(results[1]["transition"][4], RENAME_REPLY)

    def test_reply_construction_is_judged(self):
        for old, new in (
            ('[argument "owner"]]', '[argument "nobody"]]'),
            ('[["title" [row-field "title"]]]', '[["title" [row-field "absent"]]]'),
            ('[reply-value "previous"', '[reply-value "title"'),
            ('[reply-rows "notes" "note"', '[reply-rows "notes" "missing"'),
        ):
            self.assertEqual(NOTES.count(old), 1, old)
            with self.subTest(new=new), self.assertRaisesRegex(
                OperationError, "rejected"
            ):
                evaluate(NOTES.replace(old, new), [rename()])

    def test_comparison_certificates_and_exploration_carry_replies(self):
        other = NOTES.replace('"previous"', '"before"')
        for outcome in ("committed", "unknown", "aborted"):
            with self.subTest(outcome=outcome):
                self.assertEqual(
                    len(compare_models(NOTES, other, [rename(outcome)])["differences"]),
                    1,
                )
        certificate = certify(
            NOTES, [rename(observed=seen(RENAMED, PUT, RENAME_REPLY))]
        )
        self.assertTrue(recheck(NOTES, certificate))
        call = {k: v for k, v in rename("unknown").items() if k != "state"}
        graph = explore(NOTES, STATE, [call], depth=1)
        self.assertEqual(len(graph["edges"][0]["to"]), 2)
        self.assertEqual(graph["edges"][0]["transition"][4], RENAME_REPLY)

    def test_record_fields_may_be_observed_in_any_order(self):
        two = NOTES.replace(
            '[["title" [row-field "title"]]]',
            '[["title" [row-field "title"]] ["owner" [row-field "owner"]]]',
        )

        def listing(fields):
            records = [["a", fields("first")], ["b", fields("second")]]
            return {
                "command": "list",
                "args": {"owner": "u"},
                "state": STATE,
                "outcome": "committed",
                "observed": seen(STATE, [], [["reply-rows", "notes", records]]),
            }

        results = evaluate(
            two,
            [
                listing(lambda t: [["title", t], ["owner", "u"]]),
                listing(lambda t: [["owner", "u"], ["title", t]]),
            ],
        )["results"]
        self.assertEqual([r["observed_matches"] for r in results], [True, True])
        with self.assertRaisesRegex(OperationError, "distinct"):
            evaluate(two, [listing(lambda t: [["title", t], ["title", t]])])

    def test_a_row_field_under_before_is_refused(self):
        for old in (
            '[["title" [row-field "title"]]]',
            '[equal [row-field "owner"] [argument "owner"]]',
        ):
            new = (
                '[["was" [before [row-field "title"]]]]'
                if old.startswith("[[")
                else '[equal [before [row-field "owner"]] [argument "owner"]]'
            )
            with self.subTest(new=new), self.assertRaisesRegex(
                OperationError, "rejected"
            ):
                evaluate(NOTES.replace(old, new), [rename()])
        keyed = NOTES.replace(
            '[["title" [row-field "title"]]]',
            '[["was" [before [lookup "note" [row-key] "title"]]]]',
        )
        self.assertEqual(len(evaluate(keyed, [rename()])["results"]), 1)

    def test_the_scenario_protocol_refuses_a_replying_command(self):
        scenario = {
            "initial": STATE,
            "steps": [
                {
                    "call": {k: v for k, v in rename().items() if k != "state"},
                    "choice": "0",
                }
            ],
        }
        with self.assertRaisesRegex(OperationError, "no reply"):
            run_scenario(NOTES, scenario, ["true"])

    def test_adapter_v2_returns_the_reply_and_v1_refuses_the_command(self):
        script = (
            "import json,sys\n"
            "json.load(sys.stdin)\n"
            "print(sys.argv[1])\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / "adapter.py"
            adapter.write_text(script)
            case = {k: v for k, v in rename().items() if k != "outcome"}

            def run(**response):
                answer = {"outcome": ["ok"], "state": RENAMED, "effects": PUT}
                answer.update(response)
                return run_adapter(
                    NOTES,
                    [case],
                    [sys.executable, str(adapter), json.dumps(answer)],
                    protocol=2,
                )["matches"]

            self.assertTrue(run(reply=RENAME_REPLY))
            self.assertFalse(run())
            self.assertFalse(run(reply=RENAME_REPLY[:1]))
            with self.assertRaisesRegex(OperationError, "reply"):
                run_adapter(NOTES, [rename()], [sys.executable, str(adapter)])

    def test_proof_front_ends_refuse_a_model_with_a_reply(self):
        with self.assertRaisesRegex(OperationError, "reply"):
            model(NOTES)


if __name__ == "__main__":
    unittest.main()
