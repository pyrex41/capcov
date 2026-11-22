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

## Real source test with CPython Decimal

Use CPython 3.14.7 with its standard-library C Decimal extension and the same
egglog environment as above. The runner verifies that the installed Python
implementation of Decimal is byte-identical to the pinned upstream source and
records the C extension's binary digest and libmpdec version. [CPython source](https://github.com/python/cpython/blob/v3.14.7/Lib/_pydecimal.py)

```sh
.venv/bin/python experiments/boolean-egglog/decimal_case.py > decimal-comparison.json
.venv/bin/python experiments/boolean-egglog/decimal_case.py --max-cost 12 --max-terms 10000 > decimal-wide.json
```

The corpus is the four Boolean Decimal operations used to distinguish finite,
zero, normal and subnormal values. Decimal truthiness supplies the actual
implementation of `not self` in two of those methods and is always available as
a training sibling. Each fold excludes one of the four classifiers from the
learner and freezes each lane's library before constructing that classifier's
examples. The compiler reads the installed method ASTs and rejects unsupported
source shapes. Instance state and the exponent comparison supply three Boolean
inputs. Every concrete specimen supplies an explicit context, so the compiler
can omit the default-context branch.

The fixed sample covers 14 Decimal strings across two minimum exponents, including
signed zeros, finite nonzero values on both sides of the exponent threshold,
infinities and NaNs. For every operation and specimen, the Python implementation
and independently executed C extension agree on the output. The C extension
supplies the labels. The Python implementation supplies the raw state fields
and adjusted exponent used for the projection. The runner checks the translated
sibling ASTs against the C labels and exhaustively checks each rewrite over the
sibling's Boolean fields with the CapCov interpreter. The sample realizes six
of eight possible vectors. The two unobserved vectors combine a special value
with an adjusted exponent below the minimum, and the run assigns them no oracle
label. The specimen coverage is finite and uses explicit contexts.

For each fold, the runner tries every pair consisting of one distinct false
vector and one distinct true vector. The other four vectors are held out from
that fit. All specimens that share a vector stay together. The original,
direct Python normalization and egglog lanes get the same fit rows, search
limits and library learner. The two normalizers implement the same Boolean
identities, including the reducing De Morgan patterns. Each runs up to four
rounds by default and reports whether it stabilized. The direct pass sorts
commutative operands deterministically. Egglog applies commutativity in the
e-graph and also sorts operands after extraction for a stable comparison.

| Held-out operation | Sibling cost in each lane | Distinct fit pairs | Correct held-out predictions per lane | Pairs passing every held-out check |
| --- | ---: | ---: | ---: | ---: |
| `is_finite` | 58 | 8 | 20/32 | 3/8 |
| `is_zero` | 54 | 8 | 19/32 | 0/8 |
| `is_normal` | 42 | 5 | 6/20 | 0/5 |
| `is_subnormal` | 40 | 5 | 14/20 | 0/5 |

The three lanes invented zero definitions and made identical selections across
all 26 fits. Each selected program fit within eight candidate attempts, and
the wider limits preserved every selection and held-out result. Both normalizers
stabilized, and every extracted expression matched the original after operand
sorting. On one run, normalization and
validation across four folds took about 2 ms for the direct pass and 70 ms for
egglog. These formulas gave the configured rewrites no opportunity to simplify
beyond operand order. The result measures cost and reuse on this source family
and leaves the value of interacting rewrites on other families open.
