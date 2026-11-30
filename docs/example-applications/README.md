# Example applications

CapCov does not assume a source language, target language, store or wire format.
An application supplies those choices. These pages describe applications of
CapCov and what each one has to provide; nothing in them is a requirement of the
engine, and none of these pages is a validation record.

| Application | Legacy | Replacement | State |
| --- | --- | --- | --- |
| [Relational service rewrite](php-to-go-postgres.md) | PHP/MySQL service | Go/PostgreSQL service | The consumer that shaped the roadmap; its models and evidence are private |
| [Effect-typed rewrite with a frontend](php-to-koka-effect.md) | PHP application | Koka backend, TypeScript/JavaScript frontend using Effect | Illustrative; nothing is built |

A runnable one, with its results, is in
[examples/realworld](../../examples/realworld/README.md): public RealWorld
backends and the Angular frontend, checked with system models and linked
histories.

## What every application supplies

| Part | Owner |
| --- | --- |
| Operations: the boundary of the incumbent | Application |
| Observation: what a caller and the outside world can see, mapped without hiding effects | Application, reviewed |
| Models and migration decisions | Application |
| Adapters that drive an implementation and report what happened | Application |
| Assumptions about the runtime, and the tests that support them | Application |
| Comparison, checking, evidence identity and gates | CapCov |

## What CapCov can observe today

| Layer | Input and output | Limit |
| --- | --- | --- |
| Capability coverage and flows | Routes, commands, stages, entities; browser scenarios | Reachability and declared assertions, not behavior equivalence |
| [Boundary vectors](../../skills/capcov-vectors/SKILL.md) | HTTP or shell requests, responses, store changes | Two request kinds; the supplied stores are MySQL, MongoDB, Redis and S3 |
| [System models](../behavior/system-specifications.md) | String arguments in; table rows, ordered effects, a rejection label and a [reply](../behavior/replies-and-linked-models.md) out | Values are strings; no nulls or nested data |
| [Interface models and linked histories](../behavior/replies-and-linked-models.md) | Allowed actions, shown values, and a sequential caller history related to its callee history | Declared observations only; no layout, timing or concurrency |
