# RealWorld trial for capcov

A consumer of capcov, kept outside the engine. First slice: favorite,
unfavorite and read one article.

    favorites/favorites.ops   the model
    favorites/cases.py        starting states and calls (no expected results)
    favorites/adapter.py      drives a RealWorld backend over HTTP
    favorites/run.sh          BASE_URL NAME  -> runs/NAME.json
    favorites/report.py       summary of a report
    mutants.sh                a fix and two planted bugs in the Go backend
    up.sh                     start backends and Angular in Docker
    frontend/run.sh           record the article page in a browser
    frontend/ui.ops           the page model; link.json links it to the backend
    frontend/judge.sh         judge a recording
    frontend/angular-fix.patch  control for the two frontend findings
    frontend/angular-refetch.patch  on top of it: reread after a failed request
    frontend/matrix.sh        record and judge several Angular variants
    frontend/PREDICTIONS.md   verdicts expected before the failure runs

Needs Docker, Nix, and a capcov checkout at `../capcov-fork`. The upstream
projects are cloned into `vendor/`. See FINDINGS.md.
