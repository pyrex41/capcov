# Expected verdicts, written before the failure scenarios were run

The judge now takes the page's replies from the screen only. Both backends are
expected to agree (except the anonymous read on Go).

| Scenario | Published app | + angular-fix | + angular-fix + refetch |
| --- | --- | --- | --- |
| toggle, anonymousClick | matches | matches | matches |
| countMovedElsewhere | mismatch, found by the link only ("response values differ"); every case admitted by its own model | matches | matches |
| doubleClick | mismatch (page model) | matches | matches |
| lostReply: backend commits, reply dropped | mismatch, link only ("denies an earlier commit") | same mismatch | matches |
| neverSent: connection dropped before the backend | unresolved | unresolved | unresolved |
| serverError: 500 without reaching the backend | unresolved | unresolved | unresolved |
| noReply: backend commits, no reply ever | unresolved (no response) | unresolved | unresolved |
| redelivered: the same request delivered twice | matches | matches | matches |
