# Compositional Shen systems

For source evidence, static obligations, independently checked sequent proofs,
typed relational generators and stateful replay, see the
[reasoning workbench](reasoning-workbench.md). The commands below remain supported.

`capcov system` executes a complete **finite abstraction** of an application's
state and operations. The same specification supplies simulation, access
analysis, bounded workflow exploration, model comparison, observation checking,
and reproducible certificates consumed by capcov's claim evaluator.

The engine is application-independent. Application schemas, API operations,
state abstractions and adapters belong in the consuming repository. The three
models under `tests/claim_semantics/fixtures/systems` are synthetic regression
fixtures: workspace CRUD/authorization, an idempotent ledger, and an outbox
workflow. They are not implementations of a particular production service.

## Commands

Use `nix develop .#shen` (or the repository's pinned bifrost and shen-scheme
binaries; `CAPCOV_SHEN_IMPL=shen-go` selects shen-go):

```sh
capcov system evaluate --spec model.ops --input requests.json
capcov system explore --spec model.ops --input campaign.json
capcov system compare --spec intended.ops --other deployed.ops --input requests.json
capcov system certify --spec model.ops --input requests.json --out certificate.json
capcov system recheck --spec model.ops --input certificate.json
capcov system claims --spec model.ops --input certificate.json
capcov system harness --spec model.ops --input requests.json --adapter ./application-adapter
capcov system allowed --spec interface.ops --input state-and-calls.json
capcov system link --spec caller.ops --other callee.ops --input history.json
```

`PYTHONPATH=src python -m capcov system ...` and
`python -m capcov.operations.system ...` provide the same interface. Installed
wheels contain the semantic libraries; a source checkout is unnecessary.
`--fuel` sets action fuel; `--timeout` bounds each native/adapter subprocess.

Exit code 2 means invalid input or operational failure, including resource
exhaustion. Evaluate/certify/harness return 1 for a rejected supplied observation
or trace; compare returns 1 for discrepancies; explore returns 1 for reached
postcondition/schema/global-invariant violations. Claims returns 1 unless all
requested cases have support and no refutation. Recheck verifies reproduction,
so a correctly reproduced certificate containing a disagreement returns 0.
A simulation with no observation does not establish conformance.

A model that fails construction or scope judgment is refused with
`schema, scope or construction judgment failed`, followed by up to eight lines
naming the refused table, command or invariant, why, and the part. The lines
are produced only after refusal, by asking Shen's types and scope functions
about smaller parts; if none can be named, the message says so. Fix the first
lines and run again: faults of shape are reported before faults of scope.

Runnable repository examples:

```sh
PYTHONPATH=src python -m capcov system evaluate \
  --spec tests/claim_semantics/fixtures/systems/ledger.ops \
  --input tests/claim_semantics/fixtures/systems/ledger-requests.json
PYTHONPATH=src python -m capcov system explore \
  --spec tests/claim_semantics/fixtures/systems/outbox.ops \
  --input tests/claim_semantics/fixtures/systems/outbox-campaign.json
```

## Language

```text
[system "name"
  [[table "entity" ["field" [column "amount" [int32]]]
      ["field"] [[foreign "field" "other-table"]]] ...]
  [[command "operation" ["arg" ...] Precondition
      [[named "action-id" Action] ...] Postcondition] ...]
  [["invariant-id" Predicate] ...]]
```

All values on the transport are strings. Columns are text (a plain field name,
or `[column F [text]]`), canonical decimal int32, or finite enums
(`[column F [enum ["open" "closed"]]]`). Integers have no leading zero, `+`,
whitespace or negative zero. Arithmetic and sums check signed 32-bit overflow.
There are no implicit numeric conversions, floating values, nulls or optional
fields. More complex application values need an explicit abstraction.

A table has an exact field set, zero or more individually unique fields, and
foreign keys referencing another table's row key. Rows have unique `(table,key)`
identities. Schema constraints and named global invariants hold at transaction
boundaries. Temporary intermediate violations can be repaired before commit.
Initial states violating a constraint are operational errors.

| Expression | Meaning |
| --- | --- |
| `[literal V]` | String constant |
| `[argument Name]` | Declared command argument |
| `[row-key]`, `[row-field F]` | Current quantified/iterated row |
| `[lookup T Key F]` | Field of an existing row |
| `[int-add X Y]`, `[int-sub X Y]` | Checked int32 arithmetic |
| `[count-rows T]`, `[sum-field T F]` | Bounded aggregates |
| `[before X]` | Evaluate against transaction pre-state; postconditions only |

Predicates: `[yes]`, `[no]`, `[equal X Y]`, `[less-than X Y]`, `[negate P]`,
`[both P Q]`, `[either P Q]`, `[exists T Key]`, `[some-row T P]`, and
`[every-row T P]`. Boolean conjunction/disjunction short circuit. Guard a lookup
with `exists` when absence is an expected business condition; a missing lookup
or unparseable numeric expression is an operational error, not a false predicate.

| Action | Meaning |
| --- | --- |
| `[insert T Key [[F Expr] ...]]` | Create one row with exactly its schema's fields |
| `[update T Key F Expr]` | Update an existing row |
| `[remove T Key]` | Delete an existing row |
| `[publish Kind Expr]` | Append an ordered effect intent |
| `[require Label Predicate]` | Reject the transaction with Label if false |
| `[choose Predicate ThenActions ElseActions]` | Conditional composition |
| `[for-each T Predicate Actions]` | Execute a body for each selected row |

Actions read the current intermediate state. Iteration selects a snapshot of
rows at loop entry; `row-field` refers to that snapshot, while `lookup` reads the
current state. Nested iteration shadows the current row. State row order is
significant and determines effect order. Fields are sorted canonically. Named
actions must have unique IDs throughout a command, including nested branches;
loop iterations may repeat that ID in the trace. Branches and loops consume
fuel and their leaf actions contribute effects and trace entries.

The ledger fixture's postcondition compares `[sum-field "wallet" "balance"]`
with `[before [sum-field "wallet" "balance"]]`. Its explicit transfer record
implements idempotency and rejects a reused request ID with different arguments.
The engine supplies neither hidden deduplication nor hidden authorization.

A command may also declare a reply, what it returns to its caller; see
[replies and linked models](replies-and-linked-models.md).

## Judgments and guarantees

Shen's actual datatype checker judges expression, predicate, action, schema,
command and system construction. System admission also discharges scope
obligations: declared tables and fields, bound arguments, row-context use,
postcondition-only pre-state references, complete inserted records, unique
identities and bounded construction. These obligations are implemented as
Shen datatype side conditions. There is no Python operation interpreter.

Runtime evaluation checks preconditions, explicit requirements, schema
constraints, global invariants and postconditions. This is not a static theorem
that every well-formed operation preserves every invariant. An invariant failure
returns a rejected prospective transaction and no committed patch. Exploration
can expose such failures within the declared domain.

Each leaf instruction produces effects; the effect interpreter changes state.
The independent Python certificate checker reconstructs state from those effects,
checks that the trace concatenates to the effects, and checks actual writes and
emits against the native static upper bounds. It does not independently prove
predicates or trust an unverified supplied certificate. Recheck reruns all native
judgments and compares the exact evaluation, runtime and library identities.

## Requests, outcomes and traces

Input to evaluate/certify is an array of:

```json
{"command":"rename", "args":{"actor":"a","id":"i","title":"new"},
 "state":[{"table":"account","key":"a","fields":{"name":"Alice"}},
          {"table":"item","key":"i","fields":{"owner":"a","status":"open","title":"old"}}],
 "outcome":"committed"}
```

The argument names must exactly match the command declaration. An actor is an
ordinary argument whose authorization is specified by the model. It is not
authenticated by this engine.

| Outcome | Admissible observation |
| --- | --- |
| `committed` | Successful successor and all effects; none if model rejects |
| `aborted` | Pre-state and no effects |
| `unknown` | Pre-state/no effects and successful successor, if one exists |
| `rejected` | Pre-state/no effects only when the model rejects the command |

A result's `transition` is the prospective transaction, regardless of observed
outcome. Its `admissible` list applies the outcome. Rejection reasons include
precondition, explicit requirement labels and invariant failure. Missing fields,
unknown arguments, integer overflow and exhausted resources are operational
errors. They cannot be counted as a successful model rejection.

By default one such error fails the whole batch. `--case-errors`
(`case_errors=True`) on evaluate and certify instead reports the request as
`{"error":name,"observed_matches":null,"trace_valid":null}` and evaluates the
others. This applies only to errors of the command's own evaluation:
`integer-overflow`, `invalid-integer`, `empty-integer`, `noncanonical-integer`,
`lookup-row-missing`, `unbound-name` and `fuel-exhausted`. Argument-name
mismatches, undeclared commands, initial states that fail the schema or an
invariant, and runtime faults still fail the batch. If evaluating an invariant
on the initial state itself raises one of the listed errors, the request gets
that error row. An error row is neither a match nor a rejection: its
claim has no evidence either way, and the exit code is 2. Evaluations without
errors requested are unchanged.

Optional `observed` is `{state,effects}`. Shen Prolog matches it against the
finite admissible alternatives. Ordered effects are:

- `["create",table,key,[[field,value],...]]`
- `["put",table,key,field,value]`
- `["delete",table,key]`
- `["emit",kind,payload]`

Optional `trace` is `{state,effects,steps:[{name,effects},...]}`. It must exactly
match native reconstruction. This checks the prospective execution trace; an
aborted observation still matches the pre-state/no-effects alternative.

## Workflows and bounded campaigns

A campaign supplies `initial`, `calls`, `depth`, and optionally `max_nodes`:

```json
{"initial":[{"table":"job","key":"j","fields":{"status":"pending","payload":"hello"}}],
 "calls":[{"command":"send","args":{"id":"j"},"outcome":"committed"},
          {"command":"ack","args":{"id":"j"},"outcome":"unknown"}],
 "depth":3,"max_nodes":256}
```

Breadth-first exploration considers every call at every frontier state and every
admissible outcome. Optional `schedule` supplies one list of call choices per
depth, allowing fixed workflows and bounded interleavings. States merge only at
the same depth; effects remain on every edge. Parent edges preserve witnesses.
The result includes all reached invariant failures and a shortest path to the
first one. A precondition rejection is reported separately from an invariant
failure. To continue after an expected rejection, include a call with outcome
`rejected`; a claimed commit of that rejected call has no successor.

`argument_domain` computes Cartesian products of explicit finite argument
values. It refuses an oversized domain instead of sampling. Campaign traversal
is host-side enumeration; all operation semantics and admissibility come from
Shen. No witness within these bounds is not unbounded correctness. There is no
claim of exploring undeclared values or hidden application state.

A single command models atomic state and intent commitment. Model non-atomic
workflows as separate commands, each with its own outcome. The outbox fixture
separates sending from acknowledgment and exposes repeated delivery attempts
before acknowledgment. The engine does not guarantee exactly-once delivery,
network determinism, linearizability, or scheduler completeness.

## Model comparison

`compare` reports a case when the admissible observations differ, the named
assumptions differ, or the two models decide the command differently: one
rejects and the other does not, they reject with different labels, or both
commit with different state or effects. These are listed under `decision`, for
every outcome: a v1 outcome admits any rejection label, and `rejected` or
`aborted` can admit the same set for different commits. Action and trace names
are not compared.

## Application harness and capcov integration

An adapter executable receives one JSON object on stdin:
`{"protocol":"capcov-system-adapter-v1","request":...}`. It must reset/prepare
the target, perform the requested operation, and return exactly `{state,effects}`
on stdout. Logs go to stderr. Processes have time/output bounds and run without
a shell. The adapter is explicitly selected executable code, not a sandbox.
Before launching it, the model and requests undergo native validation, and a
request the model cannot evaluate stops the run. With `--case-errors`
(`case_errors=True`) such a request is sent to the adapter too, which may change
the target; its observation is kept in the certificate, and the report lists it
under `model_errors` with `matches` false and exit code 2. The model has no
admissible alternative for such a request, so the target's behaviour on it is
recorded and not judged.

Protocol 1 does not check rejection labels: it sends the forced outcome and
observes only state and effects, and a v1 `rejected` request admits any label.

### `capcov-system-adapter-v2`

Select it with `--adapter-protocol 2` (`protocol=2`). A case is
`{command,args,state}` with an optional `fault`, and carries no outcome, so the
adapter is not told what to expect. It receives
`{"protocol":"capcov-system-adapter-v2","request":{command,args,state,fault}}`
and returns exactly `{outcome,state,effects}`, the outcome in the R02 alphabet:

| `fault` | The adapter must | Allowed `outcome` |
| --- | --- | --- |
| `none` (default) | run the command | `["ok"]`, `["fail",["rejected",Label]]` |
| `abort` | make it fail with nothing committed | `["fail",["aborted"]]` |
| `lose-outcome` | run it without learning the result | `["info"]` |

Any other outcome is an operational failure (exit 2). Shen then judges the
observation under the reported outcome, so a wrong label, or success where the
model rejects, is a mismatch. Every result is conditional on
`reported-outcome-v1:<who>`, and a `fail` outcome also on
`definite-fail-v1:<who>`, where `<who>` is `adapter:` plus the digest of
`{"adapter":identity,"faults":faults}` from the report. The harness cannot tell
whether the adapter really applied a fault, and a certificate's digest does not
authenticate who produced it.

The harness records executable and file-argument digests and returns a certificate
binding normalized observations. Name everything else the adapter depends on with
`--adapter-artifact PATH` (repeatable; a file or a directory, hashed by content).
The identity is taken before and after the run, and a change refuses the run, so
do not declare a directory the adapter writes into, including one where an
interpreter writes caches. The same applies to a file argument: an adapter that
creates or rewrites one is refused, so pass mutable state another way. Symbolic
links and directories that cannot be listed are refused.
The harness does not discover dependencies: anything undeclared, including
interpreter imports, remote binaries and infrastructure, is outside the identity.
It does not prove observations faithfully represent the target. The consuming project must supply and review that mapping,
including transaction outcomes, row order, effect interpretation and scope.

`claims` first reproduces the certificate natively, then exports case-scoped
`system_case_matches` / `system_case_differs` evidence into a normal capcov Bundle.
The existing evaluator judges `system_case_conforms`; a missing observation has
no positive evidence, and a rejected trace supplies refutation. Certificate and
model identities are bound to the exported evidence. This is a claim about
normalized finite cases. It deliberately cannot mint operation-wide replay
qualification, completeness, reviewer admission or `model_operation_checked`.
Those existing contracts require their own explicit application adapter and
reviewer authority.

## Bounds and compatibility

1 MiB model, nesting 32, 4096 UTF-8 bytes/string, 64 tables, 512 commands,
64 fields/table, 64 named actions/command, 256 rows/state, 1–4096 action fuel,
256 requests/batch, 4 MiB request batch, 16 MiB process output, 1 MiB adapter
output, campaign depth 1–16 and up to 4096 nodes, 16384 edges and 32 MiB of serialized nodes/edges. Limits fail explicitly;
no truncated run is reported as complete. Timeout is per subprocess, not a
whole campaign deadline. Python core dependencies remain standard-library only.

The old single-operation `.op` API and frozen `model_min` remain available.
Static/observation/replay pack migrations and their existing evidence contracts
are not silently changed by this system engine. Native regression tests use the
Shen CI family; missing native tools are not accepted skips in that gate.
