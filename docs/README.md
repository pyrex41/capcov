# CapCov documentation

## Use CapCov

| Start here | Covers |
| --- | --- |
| [Guide](guide.md) | Setup, the discover–observe–reconcile workflow, and CI |
| [Entity coverage](entity-coverage.md) | Exemptions, SCIP resolution, and declared entities |
| [Capabilities](capabilities.md), [flows](flows.md), [outcomes](outcomes.md) | Coverage for specifications, user journeys, and test assertions |
| [Features](../src/capcov/features/README.md), [faults](faults.md) | Feature model coverage and fault-injection judgments |
| [Plugins](../src/capcov/PLUGINS.md), [REA importer](../src/capcov_contrib/REA.md) | Adapter extensions and imported discovery evidence |

## Check behavior and rewrites

| Start here | Covers |
| --- | --- |
| [Replay vectors](../skills/capcov-vectors/SKILL.md) | Compare responses and effects on the same inputs and starting state |
| [System specifications](system-specifications.md), [operation specifications](operation-specifications.md) | Executable Shen models, simulation, and conformance |
| [Replies and linked models](replies-and-linked-models.md) | Reply syntax and linked histories across caller and callee |
| [RealWorld trial](../examples/realworld/README.md) | Published Go and Nitro backends and the Angular client |
| [Unified behavior system](unified-behavior-system.md), [reasoning workbench](reasoning-workbench.md) | Experimental recovery, proof checking, scenario generation, and replay |

Capability coverage tracks which behaviors a run exercised. Behavioral
conformance compares a model with observations made by an adapter. Read each
trial’s observation boundary when interpreting its results.

## Develop and explore

- The pinned toolchain, tests, release checks, and runtime choices. [Development](development.md) · [Shen runtime](shen-runtime-choice.md)
- Claims, source evidence, and configuration-sensitive call recovery. [Typed claim authority](typed-claim-authority.md) · [Environment recovery](environment-recovery.md)
- Research experiments for learning rules, synthesizing programs, and checking rewrites. [Behavioral learning](behavioral-learning.md) · [Program synthesis](behavioral-synthesis.md) · [Rewrite evaluation](../experiments/rewrite-snapshot/README.md)
- Design history, open work, and revision-bound evidence. [Foundations](foundations.md) · [Architecture decisions](adr/) · [Behavior IR](ir-specification.md) · [Roadmap](production-roadmap.md) · [Validation reports](validation/)
