# CapCov documentation

Start with the [guide](guide.md) to install CapCov, run the Go/HAR example, or
add a coverage gate to CI. Read the [explainer](explainer.md) for an overview
of coverage, replay, fault checking, and formal reasoning.

| Section | Use it to |
| --- | --- |
| [Coverage](coverage/) | Discover capabilities, account for gaps, and verify journeys and outcomes |
| [Behavior and replay](behavior/) | Write executable specifications, compare observations, and check proofs |
| [Example applications](example-applications/) | Scope a migration and see what CapCov can observe |
| [Development](development.md) | Work with the pinned toolchain, suite, and release checks |
| [Design](design/) | Review the IR, planned work, and architecture decisions |
| [Research](research/) | Read bounded experiments and comparisons |
| [Project history](history/) and [validation receipts](validation/) | Trace decisions and results to the revisions they describe |

Coverage tells you what a run exercised. Conformance compares the observations
with a model. The [RealWorld example](../examples/realworld/) shows a published
backend returning a response that disagrees with the executable model.
