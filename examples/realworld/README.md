# Example application: RealWorld (Conduit)

This trial uses the published [RealWorld](https://github.com/realworld-apps/realworld)
Go and Nitro backends and the Angular client. CapCov checks favorite,
unfavorite, and read-one-article histories against executable models. The
original applications and the patched controls are recorded separately.

The published Go backend returned `favorited: true` on an anonymous read
after another user had favorited the article. CapCov reported the mismatch.
The patched Go control matched the model on all 16 backend cases. See the
pinned revisions, frontend results, and observation limits in [Findings](FINDINGS.md).

## Run

The scripts require Docker, Nix, Python 3, and `patch`. Run them from this directory.

```sh
./fetch.sh                     # pinned upstream projects into vendor/
./variants.sh                  # patched Angular copies into runs/
./up.sh                        # both backends and Angular, on localhost 18080 and 13000
./favorites/run.sh http://127.0.0.1:18080 gin
./favorites/run.sh http://127.0.0.1:13000 nitro
python3 favorites/report.py runs/gin.json
./frontend/matrix.sh published=vendor/angular-realworld-example-app \
  fixed=runs/angular-fixed refetch=runs/angular-refetch
./mutants.sh                   # a fixed and two broken Go backends
docker rm -f rw-gin rw-nitro rw-angular
```

`favorites/run.sh` exits 1 when a case mismatches, which is expected for the
published Go backend.

The scripts execute third-party code in containers. The browser run resolves no
host but localhost, so the app's hard-coded public demo API is never contacted.

## Files

| Path | Contents |
| --- | --- |
| `favorites/favorites.ops` | Backend model |
| `favorites/cases.py`, `adapter.py` | Starting states and calls; HTTP adapter |
| `frontend/ui.ops`, `link.json` | Article page model and its link to the backend |
| `frontend/record.mjs`, `judge.py` | Browser recorder and judge |
| `frontend/*.patch` | Frontend controls for the findings |
| `frontend/PREDICTIONS.md` | Verdicts written before the failure runs |
