# Behavior and replay

Start with [system specifications](system-specifications.md) to run a bounded
state model or check recorded executions. Use [replay vectors](../../skills/capcov-vectors/SKILL.md)
to compare two implementations on the same starting state and input.

| Reference | Use it for |
| --- | --- |
| [System specifications](system-specifications.md) | Simulation, scenarios, evidence, and model comparisons |
| [Operation specifications](operation-specifications.md) | The compatible single-operation API |
| [Replies and linked models](replies-and-linked-models.md) | Response values and caller/callee histories |
| [Reasoning workbench](reasoning-workbench.md) | Source evidence, proofs, and replay |
| [Adapters and induction](adapters-and-induction.md), [loop induction](loop-induction.md), [snapshot completion](snapshot-completion.md) | Proof rules and their supported cases |
| [Typed claim authority](typed-claim-authority.md) | Typed Shen checking and independent claim judgments |
| [Unified behavior system](unified-behavior-system.md), [behavior and effects](behavior-effects.md) | Recovery claims, store contracts, and qualification |
| [Behavior progress](behavior-progress.md) | Reported product scope and progress |

The [publication example](../../examples/behavior-publication/) exercises
recovery and replay. The [RealWorld example](../../examples/realworld/)
checks published applications against a model.
