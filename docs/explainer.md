# What CapCov can establish about software behavior

CapCov, short for **Capability Coverage**, started as a way to compare what a
system can reach with what a test run actually exercised. The
`pyrex41/capcov` fork also contains tools for comparing implementations,
checking behavior under faults, and proving properties of executable models.

> What can this software do, what does the available evidence establish, and
> where are we still blind?

Shared handlers can give a test suite high line coverage while an entire
endpoint remains untouched. A rewrite adds another question. The endpoint can
run on both versions and still return a different result or leave different
data behind. CapCov answers these questions at different boundaries and records
what each check measured.

## 1. Discover what the system can do and what ran

```mermaid
flowchart LR
  S["Source and API contracts"] --> D["discover"]
  R["Test and traffic recordings"] --> O["observe"]
  D --> C["reconcile"]
  O --> C
  C --> F["Four coverage cells and unresolved findings"]
  F --> P["report"]
  F --> G["gate with scoped exemptions"]
```

A **surface** is an entry point such as an HTTP route or pipeline stage. An
**entity** is what that surface reaches, such as a table or resource. An adapter
may use the route itself as the entity when its scope ends at the HTTP boundary.

| Cell | What the evidence says |
| --- | --- |
| `both` | Discovery found a path and the run touched the entity. |
| `static_only` | Discovery found a path and the run supplied no matching observation. |
| `runtime_only` | The run touched an entity that discovery did not account for. |
| `neither` | A known entity has neither a discovered path nor a runtime observation. |

Unresolved findings are tracked alongside these four cells. The gate checks
unexplained gaps, including supported blind-spot findings. Exemptions name the
cell, date, and reason. A stale exemption fails the gate when the report no
longer supports it. The denominator is bounded by what the configured adapters,
probes, and declarations can identify. An adapter that cannot see an entire
layer can only expose the limitations it knows about.

Tree-sitter queries find selected source structures. The SCIP resolver adds
cross-file symbol evidence and reports remaining call sites from its supported
syntax census. Environment recovery follows declared configuration into
candidate handler, callback, and worker edges while keeping unresolved choices
visible. Plugins include Laravel route discovery and the REA evidence importer.
Runtime probes include pytest, HAR, and externally driven browser runs. The load
probe defines a contract for a driver.

Discovery and observation artifacts bind to the configured source snapshot.
Reconciliation checks that identity. The development guide explains cached
manifests and the separate verification walk. A passing coverage gate says
which obligations had execution evidence under the chosen policy. Assertions and
behavioral checks supply the evidence for what the execution actually did.

[Getting started](guide.md) · [Coverage references](coverage/) · [Source snapshots](development.md)

## 2. Check product features, journeys, and outcomes

| Command | Question it answers |
| --- | --- |
| `capcov capabilities` | Do OpenSpec requirements, discovered implementations, and logged executions agree? |
| `capcov features` | How does coverage roll up through the selected feature model and its constraints? |
| `capcov flows` | Which journeys can reach the modeled steps, and did the observed run satisfy the required assertions? |
| `capcov outcomes` | Did the exact tests required for a business outcome run and pass with fresh evidence? |

A flow plan can supply prerequisite steps to a browser runner. For example, a
save-and-read journey can verify that the new record is visible after the save.
The planning model, source obligations, browser observations, and outcome
assertions each contribute their own evidence.

[Capabilities](coverage/capabilities.md) · [Features](../src/capcov/features/README.md) ·
[Flows](coverage/flows.md) · [Outcomes](coverage/outcomes.md)

## 3. Compare a rewrite at its boundaries

Boundary vectors record a case against an incumbent and replay it against a
candidate. A case binds the operation, inputs, starting state, expected
observations, and comparison policy. The comparator can identify a differing
response field or store delta. HTTP, form, shell, and webhook drivers are
available, alongside store-specific support for MySQL/MariaDB row binlogs,
MongoDB, Redis, and S3. The consumer supplies fixtures and reset behavior.

Freeze the normalization policy before comparing. If it masks a timestamp or
generated identifier, the resulting judgment applies to the remaining fields.
Cases that cannot run and state that cannot be observed remain gaps. The
Laravel request-rule importer can help propose test inputs for supported rules.

[Boundary vectors](../skills/capcov-vectors/SKILL.md) · [PHP-to-Go migration example](example-applications/php-to-go-postgres.md)

## 4. Exercise faults and ambiguous outcomes

The fault harness records what happened when a program crosses crash points or
a service delays, duplicates, refuses, or loses the reply to an operation.
Histories distinguish `ok`, `fail`, and `info`. An ambiguous outcome belongs
under `info` when the operation might still have taken effect. Final store reads
and closure evidence can help establish what survived.

The supplied fault experiments can enumerate bounded schedules or use
Hypothesis to explore them. Invariant checks can surface duplicate effects,
lost acknowledgements, orphaned changes, and split outcomes. A pending write at
the end of an observation can keep a judgment unresolved.

[Fault harness and invariants](coverage/faults.md)

## 5. Judge claims with explicit evidence

A receipt can establish that two implementations agreed on a set of cases.
A model-conformance judgment additionally needs a model, an appropriate
observation boundary, and evidence for the claimed result. CapCov's observation
and replay rule packs keep these judgments distinct.

The claim rules distinguish evidence producers. An application observation,
a model-checking result, and a reviewer admission satisfy different premises.
Rules that use absence need the corresponding scoped completeness evidence.
An absent row alone does not establish that a write never happened. Assumptions
can be withdrawn and dependent claims reevaluated through
`capcov experiment claims assumptions invalidate`.

The Python evaluator is available on its own. Supported differential checks
compare it with Soufflé, including a compiled Soufflé lane in the development
toolchain. Rule-pack validation and Shen authority checks are separate from
running those evaluation kernels. The selected mode and receipt determine
which checks actually ran.

[Typed claim authority](behavior/typed-claim-authority.md) · [Development checks](development.md)

## 6. Execute and reason about models

```mermaid
flowchart LR
  M["Executable .ops model"] --> S["system: simulation and conformance"]
  M --> P["reason: proofs and scenario search"]
  H["Independent application observations"] --> S
  S --> Q["Scoped judgments"]
  P --> Q
  Q --> B["behavior: qualification evidence and open obligations"]
```

- **`capcov system`** runs executable Shen models of state, commands, effects,
  and replies. It checks bounded scenarios and can link recorded caller and
  callee behavior.
- **`capcov reason`** connects source evidence, proof obligations, scenario
  generation, and replay. The loop and snapshot rules cover arbitrary finite
  lengths within their stated restrictions. A proof establishes a property of
  the model under its premises. Applying it to a deployed service requires
  evidence connecting the model to that service.
- **`capcov behavior`** collects recovery claims, store contracts, execution
  receipts, and qualification obligations for a migration slice. The
  publication example exercises the supported Shen Step interface, SQLite
  coexistence checks, and a TLA+ protocol. That example supplies scoped evidence
  for the fixture.

The [RealWorld trial](../examples/realworld/) used existing upstream Go and
Nitro backends and the Angular client. In the published Go backend, an anonymous
read returned `favorited: true` after someone else favorited the article.
CapCov reported the mismatch against the model. The trial also checks browser
and API histories together, including a lost-reply scenario where the linked
history catches a discrepancy. The findings identify the original apps,
patched controls, and which effects the HTTP observer could measure.

[System specifications](behavior/system-specifications.md) · [Reasoning workbench](behavior/reasoning-workbench.md) ·
[Behavior qualification](behavior/unified-behavior-system.md) · [RealWorld findings](../examples/realworld/FINDINGS.md)

## 7. Turn ambiguity into a better test

`capcov learn` looks for bounded rules in recorded observations, keeps
exceptions visible, and checks candidates on held-out operations.
`capcov synthesize` and the reasoning workbench include experimental
DreamCoder-style search over bounded Boolean programs. A learned instruction
can be useful across sibling operations. Two candidates that fit known
observations may still disagree on another input. That input is a proposal for
an independent replay or an intent decision.

The useful output is a more discriminating test and a clearer statement of
what remains open. Put the new observation beside the existing evidence and
rerun the relevant check.

[Behavioral learning](research/behavioral-learning.md) · [Program synthesis](research/behavioral-synthesis.md) · [Documentation index](README.md)
