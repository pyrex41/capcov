# Example: legacy PHP to a Koka backend and an Effect frontend

An illustrative application: a PHP system is replaced by a backend written in
[Koka](https://koka-lang.github.io/koka/doc/book.html) and a TypeScript or
JavaScript frontend using [Effect](https://effect.website/). Nothing here is
implemented or tested. It exists to check that CapCov's contracts do not depend
on one stack.

## Backend

| Need | CapCov part | The application adds |
| --- | --- | --- |
| Inventory of what PHP serves | Static adapters; the contributed Laravel route reader and validator miner if the incumbent is Laravel | Discovery for anything else |
| Same inputs, same observable behavior | Boundary vectors: record PHP, replay against Koka from the same state | Fixture, drivers, normalization review |
| Critical state changes and effects | A system model, driven through [`capcov-system-adapter-v2`](../behavior/system-specifications.md) | A program or shim that reads the JSON request and reports outcome, state and effects |
| Faults | The adapter's `abort` and `lose-outcome` directives | Real injection; the harness cannot tell whether a fault was applied |

Koka's effect types and handlers give one place to put production, recording and
fault behavior. Two cautions:

* A recording handler records the effects the program asked for. Evidence about
  what happened must be read from the store or the receiving service by code that
  does not go through the handlers under test.
* An effect signature does not state preconditions, invariants, isolation or
  delivery. Those remain model obligations or declared assumptions.

## Frontend

| Need | CapCov part | The application adds |
| --- | --- | --- |
| Which screens and actions exist | Flow obligations; tree-sitter discovery with a query for the source | Queries and the reviewed behavior model |
| Which of them a browser run reached | Browser and HAR probes, flow runs and gates | Runner and scenarios |
| What the backend was asked | Boundary vectors or HAR at the HTTP edge | A contract shared with the backend model |

Effect's typed errors and services help list the failures a screen must handle
and swap real services for test ones. As with Koka, the types describe the
program, not the observed behavior.

## Models of the two sides

[Replies, interface models and linked histories](../behavior/replies-and-linked-models.md)
give the frontend a model of what it holds, allows and shows, give backend
commands a reply, and relate a sequential frontend history to the backend
history it caused. The application supplies both models, the link declaration,
the observations and their order.

## What this application still needs

* Observing the two sides independently. Neither side's types or handlers are
  evidence of what happened.
* Concurrent users and overlapping requests, which sequential histories exclude.
* Structured values, nulls, and lists passed from a reply into the interface.
* Layout, rendering, timing and accessibility, which these models do not describe.

## Unverified

* Maturity of database, HTTP and TLS libraries for Koka. The Koka book
  describes version 3 as a research language.
* Availability of a Koka grammar for tree-sitter discovery.
* TypeScript call-graph indexing: this repository's pinned indexers do not
  include one.
