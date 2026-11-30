"""Why a system model was refused (shen/system-explain.shen).

Expected messages are written by hand. Each broken model differs from an
accepted one in one place.
"""

import os
from pathlib import Path
import shutil
import unittest

from capcov.operations import OperationError
from capcov.operations.system import _refusal, evaluate

NATIVE = bool(shutil.which("bifrost") and os.environ.get("BIFROST_SHEN_GO"))
if os.environ.get("CAPCOV_SHEN_REQUIRED") and not NATIVE:
    raise RuntimeError("explanation tests require native Shen")

MODEL = """[system "notes"
 [[table "user" ["name"] ["name"] []]
  [table "note" ["owner" "title" [column "size" [int32]]] [] [[foreign "owner" "user"]]]]
 [[command "rename" ["id" "title"]
    [exists "note" [argument "id"]]
    [[named "set" [update "note" [argument "id"] "title" [argument "title"]]]
     [named "each" [for-each "note" [equal [row-field "owner"] [argument "id"]]
        [[named "touch" [publish "seen" [row-key]]]]]]]
    [equal [before [count-rows "note"]] [count-rows "note"]]
    [reply [reply-value "title" [lookup "note" [argument "id"] "title"]]
           [reply-rows "mine" "note" [yes] [["owner" [row-field "owner"]]]]]]
  [command "add" ["id" "owner"] [yes]
    [[named "add" [insert "note" [argument "id"]
       [["owner" [argument "owner"]] ["title" [literal "t"]] ["size" [literal "0"]]]]]]
    [yes]]]
 [["named" [every-row "user" [negate [equal [row-field "name"] [literal ""]]]]]]]"""

HEADER = "native system rejected input: schema, scope or construction judgment failed"

# (what to replace, replacement, the reason expected)
CASES = [
    # shape
    ('["name"] ["name"] []]', '["name"] [["name"]] []]',
     'table "user": a unique entry is one field name: ["name"]'),
    ('[[foreign "owner" "user"]]', '[["owner" "user"]]',
     'table "note": a foreign key is written [foreign Field Table]: ["owner" "user"]'),
    ('[column "size" [int32]]', '[column "size" [text "x"]]',
     'table "note": a field is a name or [column Name [text|int32|enum Values]]: '
     '[column "size" [text "x"]]'),
    ('[exists "note" [argument "id"]]\n', '[exists "note" "id"]\n',
     'command "rename", precondition: not an expression: "id"'),
    ('[publish "seen" [row-key]]', '[publish "seen"]',
     'command "rename", action "each", action "touch": not an action: [publish "seen"]'),
    # scope
    ('[publish "seen" [row-key]]', '[publish "seen" [argument "nobody"]]',
     'command "rename", action "each", action "touch": undeclared argument: "nobody"'),
    ('[update "note" [argument "id"] "title"', '[update "note" [argument "id"] "body"',
     'command "rename", action "set": unknown table or field: [update "note" "body"]'),
    ('[exists "note" [argument "id"]]\n', '[exists "memo" [argument "id"]]\n',
     'command "rename", precondition: unknown table: "memo"'),
    ('[exists "note" [argument "id"]]\n', '[equal [row-key] [argument "id"]]\n',
     'command "rename", precondition: there is no current row here: [row-key]'),
    ('[equal [row-field "owner"] [argument "id"]]', '[equal [row-field "name"] [argument "id"]]',
     'command "rename", action "each": table "note" has no field: "name"'),
    ('[exists "note" [argument "id"]]\n', '[equal [before [literal "a"]] [argument "id"]]\n',
     'command "rename", precondition: before is only allowed in a postcondition or reply: '
     '[before [literal "a"]]'),
    ('["size" [literal "0"]]', '["title" [literal "0"]]',
     'command "add", action "add": an insert sets exactly the table\'s fields, each once: '
     '["owner" "title" "title"]'),
    ('[named "add" [insert', '[named "add" [remove "note" [argument "id"]]] [named "add" [insert',
     'command "add": duplicate action name: "add"'),
    ('["id" "owner"] [yes]', '["id" "owner" "id"] [yes]',
     'command "add": duplicate argument: "id"'),
    ('[command "add"', '[command "rename"', 'system: duplicate command: "rename"'),
    ('[foreign "owner" "user"]', '[foreign "owner" "account"]',
     'table "note": a foreign key names an unknown table: "account"'),
    ('["name"] ["name"] []]', '["name"] ["email"] []]',
     'table "user": unknown unique field: "email"'),
    ('[reply-rows "mine" "note" [yes]', '[reply-rows "title" "note" [yes]',
     'command "rename": duplicate reply name: "title"'),
    ('[["owner" [row-field "owner"]]]', '[["owner" [before [row-field "owner"]]]]',
     'command "rename", reply "mine": a reply cannot use a row field under before: '
     '[before [row-field "owner"]]'),
    ('[row-field "name"] [literal ""]', '[argument "name"] [literal ""]',
     'invariant "named": undeclared argument: "name"'),
]


ACCEPTED_CALL = {
    "command": "add",
    "args": {"id": "n", "owner": "u"},
    "state": [{"table": "user", "key": "u", "fields": {"name": "u"}}],
    "outcome": "committed",
}


@unittest.skipUnless(NATIVE, "real pinned Shen runtime required")
class ExplainTests(unittest.TestCase):
    def refusal(self, source):
        with self.assertRaises(OperationError) as caught:
            evaluate(source, [ACCEPTED_CALL])
        return str(caught.exception).split("\n")

    def test_the_unchanged_model_is_accepted_and_has_no_reason(self):
        result = evaluate(MODEL, [ACCEPTED_CALL])["results"][0]
        self.assertEqual(result["transition"][0], "result")
        self.assertEqual(
            _refusal(MODEL, 60),
            HEADER + "\n- the refused part could not be located",
        )

    def test_each_fault_is_named_where_it_is(self):
        for old, new, reason in CASES:
            self.assertEqual(MODEL.count(old), 1, old)
            with self.subTest(reason=reason):
                self.assertEqual(
                    self.refusal(MODEL.replace(old, new)), [HEADER, "- " + reason]
                )

    def test_accepted_fixture_models_yield_no_reason(self):
        fixtures = [
            path.read_text()
            for path in sorted((Path(__file__).parent / "fixtures").rglob("*.ops"))
            if "[system " in path.read_text()
        ]
        self.assertGreaterEqual(len(fixtures), 8)
        for source in fixtures:
            self.assertIn("could not be located", _refusal(source, 60))

    def test_a_long_list_of_faults_is_cut(self):
        many = MODEL
        arguments = " ".join(f'[named "p{i}" [publish "k" [argument "x{i}"]]]' for i in range(12))
        many = many.replace('[[named "add" [insert', f'[{arguments} [named "add" [insert')
        lines = self.refusal(many)
        self.assertEqual(len(lines), 10)
        self.assertEqual(lines[-1], "- and 4 more")


if __name__ == "__main__":
    unittest.main()
