# Boolean synthesis with egglog

1. Enumerate CapCov's primitive Boolean grammar by AST cost. Apply bounded egglog rewrites at each cost and extract one representative per discovered equality.
2. Compare against `capcov.boolean_search.search` with the same examples, grammar, AST cost limit and generated-term cap. Check fits and disagreements with `capcov.synthesis.eval_program`.
3. Exercise the existing sparse contract and XOR cases, plus a deliberately insufficient budget. Record candidate counts, runtime, and the exact scope of any equivalence result.

## Run the comparison

From the repository root with Python 3.12 or newer:

```sh
python -m venv .venv
.venv/bin/python -m pip install -e . -r experiments/boolean-egglog/requirements.txt
.venv/bin/python experiments/boolean-egglog/compare.py > egglog-comparison.json
.venv/bin/python experiments/boolean-egglog/compare.py --max-cost 3 > egglog-cost-limit.json
```

Supply a path to a JSON array of contracts or an existing full-contract document with a `target`. Each contract contains an `id`, Boolean `examples`, and optional `reachable_inputs`, as in [cases.json](cases.json). The runner accepts up to 16 cases, eight Boolean inputs and 256 fitting rows per case. Use `--max-cost`, `--max-terms`, `--rewrite-rounds` and `--max-probes` to bound the run. With pytest installed, run `python -m pytest experiments/boolean-egglog/test_compare.py` in the same environment.

The baseline keeps one representative per truth vector on the fitting rows. The egglog search keeps representatives of e-classes discovered by unconditional Boolean laws, including identities, idempotence, commutativity and double negation. Fitting rows are used to score extracted programs outside the e-graph. Programs that agree on fitting rows may still differ on unobserved inputs. The finite equivalence result in the report compares two selected programs on every assignment of the supplied Boolean fields using the CapCov interpreter. It applies only to those programs and that projection. Each disagreement refit validates both predictions and the observed rows through the same independent interpreter. A producer-supplied probe carries an unlabelled input, so the producer or oracle still owns the answer and reachability.

The settings cap the same AST cost and number of candidate submissions in each engine. The baseline can stop as soon as a candidate fits, counts one attempt per candidate it considers, and skips commutative duplicates. The egglog path registers complete or term-limited cost batches before testing for a fit, uses some redundant terms to expose equivalence, and reports runtime and rule matches separately. A term or cost stop leaves the search bounded and incomplete for any broader grammar or limits. The run compares the primitive Boolean grammar, with learned calls, library invention and effects outside its scope. Existing synthesis and Soufflé paths need no egglog dependency.

## Initial run

With egglog 14.0.0 and a cost limit of 7, both engines found a cost-1 fit for the sparse contract and a cost-1 alternative with the opposite result at the probe. Both found cost-4 XOR and the independent interpreter found agreement on all four assignments. The XOR fit required 43 baseline attempts and 109 egglog registrations with 285 native rule matches. The baseline completed that fit in about 0.09 ms and the egglog pass in about 33 ms on one local run. These timings describe this small experiment and include the cost of creating the e-graph. At a cost limit of 3, both stopped at the cost bound for XOR.

## Library invention across equivalent siblings

```sh
.venv/bin/python experiments/boolean-egglog/library_case.py > egglog-library.json
.venv/bin/python experiments/boolean-egglog/library_case.py --max-cost 12 --max-terms 10000 > egglog-library-wide.json
```

This synthetic corpus has six renamed sibling programs. Their common five-input Boolean subexpression appears in plain syntax and in several De Morgan forms, under different outer operators. All four lanes use CapCov's existing library learner. They receive the original ASTs, commutative operand sorting alone, a single bottom-up Python pass using the two reducing De Morgan patterns, or egglog extraction plus commutative operand sorting. The reference interpreter checked each rewritten sibling on every possible assignment, 480 per transformation. The libraries are frozen before the separate target is constructed. A direct Boolean function labels 27 target fitting rows and five sealed rows. Every lane receives the same target examples and search limits.

| Library input | Input corpus size | Definition-inclusive size | Learned library savings | Selected program | Sealed checks |
| --- | ---: | ---: | ---: | --- | --- |
| Original ASTs | 174 | 173 | 1 | Term budget reached | Unavailable |
| Operand sorting alone | 174 | 173 | 1 | Term budget reached | Unavailable |
| Direct De Morgan pass | 138 | 128 | 10 | Role-bound call after eight attempts | 5/5 |
| Egglog-normalized ASTs | 138 | 128 | 10 | Role-bound call after eight attempts | 5/5 |

Sizes use CapCov's existing library cost function. Of the 45-unit advantage over the original lane, 36 came from simplifying the syntax and nine from increased library compression. The same improvement came from two reducing De Morgan rewrites in one direct pass. Both rewrite lanes found a definition supported by all six siblings and selected its call on the held-out target. The original and sorting-only lanes reached 10,000 attempts on the wider run, while the other two selected the same calls as on the default run. This corpus measures the benefit of normalization and shows no additional library or fit benefit from egglog.
