# CapCov

CapCov compares what source code or an API contract says a system can do with
what its tests or recordings actually exercise. It reports uncovered routes,
commands, and data operations, along with behavior that discovery missed. An
optional CI gate enforces your coverage policy.

**[The guide](docs/guide.md)** covers installation, adapters, a runnable example,
and CI. The [explainer](docs/explainer.md) shows how coverage, replay, and formal
reasoning fit together. Browse the [documentation index](docs/README.md) for
individual commands and examples.

## Try it

Install the fork with Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).
From a checkout, run the bundled Go example against its saved HTTP recording.

```sh
uv tool install "capcov[treesitter] @ git+https://github.com/pyrex41/capcov"
cd examples/go-har
capcov discover --target . --out capcov.capabilities.json
capcov observe --target . --probe har --out observed.json -- e2e/run.har
capcov reconcile capcov.capabilities.json observed.json --out coverage.json
capcov report coverage.json
```

The report identifies the archive route as uncovered. The recording exercises
the list and create routes. [Walk through the example](docs/guide.md#quick-start).

## Examples

- [Python and pytest](examples/python-pytest) records request and ORM activity from the test process.
- [RealWorld](examples/realworld) compares existing Go and Nitro backends against an executable favorites model and checks the Angular client. It identified an incorrect `favorited` value on anonymous reads in the published Go backend.
- [Behavior publication](examples/behavior-publication) explores source-bound recovery, SQLite replay, and worker protocol checks.

[Contributing](CONTRIBUTING.md) · [Development](docs/development.md) · [MIT license](LICENSE)
