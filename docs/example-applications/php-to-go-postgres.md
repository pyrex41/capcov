# Example: relational service rewrite (PHP/MySQL to Go/PostgreSQL)

The consuming application that shaped the roadmap has approximately 230 API
paths, PHP/MySQL legacy behavior and a Go/PostgreSQL replacement, with DocDB and
Redis. Its inventory, semantics and deployment contracts live in the consuming
repository; the count is a report to reconcile, not a verified denominator.

Choices that belong to this application:

* **Stores.** Seed and read mappings for MySQL and PostgreSQL, tested against
  pinned real services. Transaction rollback, committed-but-response-lost
  outcomes, uniqueness, foreign keys, concurrent writes and schema drift
  (roadmap W6b).
* **Further stores.** Namespaces, clocks, consistency and worker barriers for
  DocDB, Redis and queues (roadmap W6c).
* **Semantics that differ between the stacks.** Isolation levels, collation,
  integer ranges, null and missing values, timestamps and ordering each need a
  declared mapping or a migration decision.
* **Evidence.** A model, a test against a substitute service or a proof about a
  model says nothing about the PHP or Go program by itself.
