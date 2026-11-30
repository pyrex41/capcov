# Replies, interface models and linked histories

The fork ships reply declarations and bounded linked-history checking. The
design below records the choices behind those features, including the
response-values decision in the [IR specification](../design/ir-specification.md).
For a runnable example, see the [RealWorld trial](../../examples/realworld/README.md).

Nothing here assumes a language, store, wire format or kind of caller. A
*caller* may be a browser interface, a command-line tool, a mobile application
or another service. A *callee* is whatever it calls.

## 1. Replies

### Form

A command may declare a reply as a sixth part:

```text
[command N Args Pre Actions Post [reply Part ...]]
```

A part is one of:

```text
[reply-value Name Expr]                          one named value
[reply-rows Name Table Pred [[Field Expr] ...]]  one record per selected row
```

**Choice: a separate command part, not an action.** Whether a command replies is
then visible without walking branches, and replies touch neither effects nor the
action trace.

**Choice: evaluated on the final state**, after the actions, the schema, the
invariants and the postcondition have all passed. `[before X]` is allowed, so a
command can return a previous value. A rejected command has no reply; its label
is what the caller gets.

**Choice: `reply-rows` records are ordered by the UTF-8 bytes of the row key**, not by
state order. State order is observable elsewhere in the model, but a target
store need not reproduce it, and a reply is where that would hurt most. Within a
`reply-rows` part, `[row-key]` and `[row-field F]` refer to the current row. Part names
are unique in a command. `[before ...]` may not contain `[row-field F]` here: it
changes the state that is read, not the current row. Observed record fields may
come in any order and must be distinct. A reply holds at most 16 parts and a record at most 64
fields.

Values are strings, as everywhere in the model. There are no nulls, numbers or
nested records. A missing optional value is expressed with a separate part or a
`reply-rows` part that selects nothing.

### Results and admissibility

Only a command with a reply has a longer result:

```text
[result State Effects Trace Reply]
Reply = [["reply-value", Name, V] | ["reply-rows", Name, [[Key, [[Field, V] ...]] ...]] ...]
```

| Outcome | Reply in the admissible alternative |
| --- | --- |
| `ok` | required, and equal |
| `fail` | none; a rejection's label is checked as before |
| `info` | none, in both alternatives: the caller did not receive it |

An observation is `{state, effects}` plus `reply` when the caller received one.
A missing reply under `ok`, a reply under `info` and a different reply are all
mismatches. An error while evaluating a reply expression is an error of the
command, handled like any other.

A command without a reply keeps byte-identical v1 output (gate G5).

### Consumers

* Adapter protocol 2 may return `reply`. Protocol 1 has nowhere to put one, so
  the harness refuses a command that declares a reply under protocol 1.
* The scenario adapter protocol v1 has no reply either; it refuses such commands.
* `compare` reports different replies under every outcome.
* The loop, completion, proof and property front ends refuse a model whose
  command declares a reply. They have not been extended to reason about one.

## 2. Interface models

An interface needs no new semantics. It is an ordinary system model:

| Question | Model construct |
| --- | --- |
| What does it hold? | Tables of view state |
| What can the user do? | Commands |
| What does it **allow** now? | The commands whose precondition holds |
| What does it **show** now? | The reply of a declared read-only command |

`allowed(model, state, calls)` (`capcov system allowed`, input
`{state, calls}`) evaluates each candidate call and returns those whose
precondition holds. A call whose evaluation fails is `unresolved` (exit 2). A call rejected by a later `require` is still allowed:
the control was available and the attempt was refused. Because the engine reports
a false precondition with the label `precondition`, a model that uses that label
in `require` is refused here.

**Choice: allowed means the precondition holds**, not that the command would
commit.

This checks declared observations of an interface against a model. It is not a
test of layout, rendering, timing, focus or accessibility, and it only knows the
controls the application declares.

## 3. Linked caller and callee histories

    capcov system link --spec caller.ops --other callee.ops --input history.json

The input is `{link, caller, callee, order}`. Exit 0 is `matches`, 1 is
`mismatch`, 2 is `unresolved` or an operational failure. A runnable synthetic
pair is under `tests/claim_semantics/fixtures/linked`.

### Inputs

* two certificates, the caller's and the callee's (`null` for a side with no
  observed case);
* a link declaration;
* one total order over both sides' cases, `[["caller",0],["callee",0], ...]`,
  keeping each certificate's own order.

```json
{
  "format": "capcov-link-v1",
  "requests": [
    {
      "emit": "rename-requested",
      "command": "rename",
      "key": "request",
      "args": {"id": {"literal": "a"}, "title": {"argument": "title"}},
      "responses": {
        "ok":       {"command": "renamed", "key": "request", "args": {"title": {"reply": "title"}}},
        "rejected": {"command": "refused", "key": "request", "args": {"why": {"label": true}}},
        "aborted":  {"command": "failed",  "key": "request", "args": {}},
        "info":     {"command": "unsure",  "key": "request", "args": {}}
      }
    }
  ]
}
```

A caller command asks for something by publishing the effect `emit` with the
request's key as its value. A callee case of `command` whose argument `key` has
that value is an invocation of the request. `args` gives every other callee
argument as a literal or as an argument of the caller command that published the
request, so the checker knows exactly what was asked. The caller learns the
result by running one of the response commands, whose arguments are the key and
the values listed for that arm: the `ok` arm may carry reply values, the
`rejected` arm the label.

**Choice: the correlation is one declared string.** The R02 intent namespace is
not implemented, and this does not anticipate it.

All four response arms are required, so an unknown result cannot be silently
treated as success.

### Rules

| Violation (`mismatch`) | Meaning |
| --- | --- |
| a case is not admitted by its own model | the side does not conform |
| a callee case that no earlier caller request accounts for | orphan or unlinked invocation |
| a caller effect no link names | undeclared request |
| invocations of one key with different arguments | a retry changed the request |
| more than one invocation of one key changed callee state or emitted effects | duplicate commit |
| invocation arguments other than those declared and asked | the callee did something else |
| a response command that does not match the latest invocation of its key: wrong arm or wrong value | the caller was told something that did not happen |
| a `rejected` or `aborted` response when any invocation of the key committed | an earlier commit was denied |
| two definite responses to one invocation | the caller was told twice |

| Open (`unresolved`) | Meaning |
| --- | --- |
| a request with no observed invocation | lost, or not observed |
| the latest invocation of a key with no response | the caller's view was not observed |
| a definite response when the latest request has no observed invocation, or its outcome is unobserved | absence of a record proves nothing |
| a `rejected` or `aborted` response after an attempt that could not be judged | it may have committed |
| a case without an observation, or with a model error | nothing to judge |
| a side's state does not continue from its previous case | something else changed it |

Only a response the caller's observation shows was run is judged: one its model
refused or that aborted told it nothing, and one with an unknown outcome counts
only if it visibly changed something.

After an unobserved caller case, or a break in either side's state, the same
request may have been made and served unseen. A wrong arm, wrong value or second
response is then `unresolved` until both a request and an invocation of the key
are observed again. A delivery the callee commits twice with only one recorded
is not detectable this way: the checker assumes every invocation of an observed
request that matters is in the certificate, and reports a disagreement with the
latest recorded one as `mismatch`.

An unanswered invocation carries `unaccepted_response_event` when a response
to it was in the history but its own case was refused or unobserved.

Both models must pass Shen's construction judgment, including a side with no
case. The link is validated against both models first: command names, exact argument
lists, published kinds and reply value names.

A case that cannot be judged is not treated as having done nothing: after an
unobserved callee invocation a definite response is `unresolved`, and after an
unobserved caller case a request nothing accounts for is `unresolved`.

`mismatch` dominates `unresolved`, which dominates `matches`. The `info` arm may
be run whenever the key has been requested, whether or not an invocation was
observed: not knowing is always a truthful thing for a caller to report.

The checker first rechecks both certificates, so every per-case judgment is
Shen's. The rules above are plain host code over those results.

### Limits

* **First states are taken as given** (`declared-initial-state-v1`; the report
  carries their digests). A history that starts after a commit, or is cut from a
  longer one, is judged only on what it contains. Compare the digests with the
  fixture the run started from.
* **Histories are sequential.** The order is total and supplied by whoever
  recorded the history; the checker does not establish it. Concurrent caller
  histories belong to roadmap R17.
* A response can carry `value` reply parts into caller arguments, not `reply-rows`
  parts: command arguments are single strings.
* Delivery, outbox and operation semantics remain R02 PRs 2 to 5.
* A certificate is reproducible, not authenticated, and the checker cannot tell
  whether either side was observed independently.
