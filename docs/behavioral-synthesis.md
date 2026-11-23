# Behavioral synthesis

The experimental learner operates on finite, pure Boolean observations. A task supplies named Boolean inputs and an observed Boolean result. Its obligations apply only to the specified observation.

## Invent a library from sibling workflows

    python -m capcov synthesize research.json --induce-training --library-out library.json --out report.json --max-cost 12 --max-terms 500000

Use a top-level `tasks` array of siblings containing `id` and `examples`. Each example is `{"input":{"a":true,"b":false},"output":true}`. With `--induce-training`, omit all training program ASTs. The wake search solves the sibling tasks from observations. Repeated variable-renamed syntax trees become parameterized definitions if they reduce the measured size of the rewritten corpus including the definition. Distinct suffixes shared by formal argument bindings supply a simple search prior when they uniquely match fields in a new target.

A program-free `target` with `train_examples` and `heldout_examples` runs an explicit sparse-prediction experiment. Baseline and library searches receive identical fitting evidence and budgets. Search selects the first fitting expression by grammar cost and deduplicates on observable outputs. A uniquely role-bound learned call is one grammar production. Both selected programs are checked by the reference interpreter before scoring. Saved reports include their ASTs, search attempts, stopping conditions and results. Supply `--emit-go policy.go` to emit the selected program.

## Fit a known contract and challenge it

    python -m capcov synthesize acceptance.json --library-in library.json --out result.json --max-cost 12 --max-terms 500000 --max-probes 32

For porting, give the target its full `examples` array and optional `reachable_inputs`. A probe is `{"id":"fixture-case","input":{"a":true,"b":false}}`. The producer owns reachability and independent adjudication. Keep the target operation and its aliases out of library invention. Search fits both baseline and assisted programs to every known answer. For each new projected input, it looks for another assisted program satisfying the entire contract and producing the opposite output. This produces a disagreement witness or a bounded search receipt. Previously covered feature vectors cannot distinguish programs in this DSL. Resolve raw witnesses against an independent oracle, retain exceptions and append the answers to the contract. A finite check only describes the exercised inputs and projection.

## Run an inventory

    python -m capcov synthesize-batch operations.json --out batch.json --max-families 100 --max-cost 9 --max-terms 50000

The input maps IDs under `operations` to `family` and Boolean `examples`. Per family, the final eligible ID in sorted order is isolated from invention. Search first solves the eligible siblings, then invents a library and fits the target's entire known contract. Inspect the budget stops, exclusions, actual call use and both fit results. `capcov learn evaluate` separately compares named observations in training and held-out operations, keeping candidate evidence independent from incumbent consistency.

## Compare Boolean search strategies

The [optional egglog experiment](../experiments/boolean-egglog/README.md) compares primitive Boolean synthesis using CapCov's observation-vector enumerator and bounded e-graph rewriting. It uses the reference interpreter to validate candidate fits, independently check equality across the finite Boolean projection, and exhibit disagreement at an unlabelled probe. The experiment also compares library invention on renamed sibling programs before and after Boolean normalization, including definition costs and the actual call selected on a separate target.

### What we found

Keep egglog experimental for now. We did not find evidence that it improves the
tested CapCov workloads enough to add it to synthesis or replace Soufflé in
claim checking. The synthesis experiment does not compare claim-checker
semantics or performance; it cannot settle whether a different engine would be
useful there.

* On sparse Boolean observations, both search strategies found a fit and an
  alternative that disagreed on an unlabelled probe. Agreement on observed rows
  did not establish that the programs were equivalent.
* On six synthetic sibling programs, normalization exposed a shared definition:
  definition-inclusive corpus cost fell from 173 to 128, and a held-out target
  used the definition. A single direct De Morgan pass achieved the same result
  as egglog, so this shows a benefit of normalization, not an egglog advantage.
* On four source-pinned CPython Decimal classifiers, the original, direct
  normalization and egglog lanes invented no definitions and selected the same
  programs across all 26 balanced training splits. Each made 59 correct
  predictions out of 104 held-out checks. The finite sample was checked against
  the separate C Decimal implementation; the projected source expressions did
  not exercise interacting simplifications.
* A bounded screen of CPython and Go source found no smaller egglog result than
  the direct pass under the configured Boolean laws. This was a syntax-level
  screen over opaque Boolean atoms, not a runtime equivalence check; 263
  expressions exceeded its size bounds.

The [experiment record](../experiments/boolean-egglog/README.md) contains the
source identities, controls, search limits and commands. A stronger reason to
adopt egglog would be a source-backed workload where interacting rewrites
improve a held-out synthesis outcome over a comparably capable direct
normalizer, with independently checked behavior and bounded resource costs.
