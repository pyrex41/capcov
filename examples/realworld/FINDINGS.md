# Findings, 2026-11-30: favorite / unfavorite / read

## Pinned sources

| Repository (github.com/realworld-apps) | Commit |
| --- | --- |
| realworld (spec, Hurl suite) | 4248dbe042138a357578c15a655a38c12abba353 |
| golang-gin-realworld-example-app | de2be2ab883217c609a22b3872f200d9fad9cfb9 |
| nitro-prisma-zod-realworld-example-app | 80a168e455e78cb6f8c17f2d87af4a9ff3616b35 |
| angular-realworld-example-app (see Frontend) | a7a19c511b0b25aab1d929a4c0fe6ba55aaeff5c |

capcov: main at 88649d4. Images (tags, not pinned by digest):
golang:1.24-bookworm sha256:1a6d4452c65dea36aac2e2d606b01b4a029ec90cc1ae53890540ce6173ea77ac,
oven/bun:1 sha256:3aa040e5445efa09d75bb428a64ba50db13e2b3ac9b6b0c7f145615f62b2ee18.

## Results (16 cases)

| Backend | Hurl suite (13 files) | capcov |
| --- | --- | --- |
| Nitro | pass | 16/16 match |
| Go, as published | pass | 1 mismatch (anonymous read) |
| Go + anonymous-read fix | pass | 16/16 match |
| Go + fix + favoriting twice records two | pass | caught |
| Go + fix + unfavorite removes everyone's | pass | caught (2 cases) |

The two planted bugs were chosen to be ones the suite seemed unlikely to
cover. They show the model's cases reach further on these paths, not a general
detection rate.

## Bug in the published Go backend

`GET /api/articles/:slug` without a token returns `favorited: true` once
anyone has favorited the article. The list endpoint returns `false`, as does
Nitro. Reproduced with curl.

Cause: `isFavoriteBy` (articles/models.go) queries with a struct condition
whose user ID is 0 for anonymous readers; the ORM drops zero-valued fields, so
any favorite matches. Returning false for ID 0 fixes it.
`BatchGetFavoriteStatus` already has that guard. Reported upstream 2026-11-30:
issue #62 and fix PR #63 in realworld-apps/golang-gin-realworld-example-app.

The model assumes an anonymous reader has favorited nothing. The suite does not
assert this for a favorited article.

## What was awkward in capcov

1. At the recorded CapCov revision, a rejected model gave little detail: only "schema, scope or construction
   judgment failed". Finding two syntax mistakes took bisection by command.
   The fork now reports structured refusal details for model checks.
2. Ordered effects, row order and new row keys are invisible over HTTP. The
   adapter fills them from the starting state and the `mark` argument, so those
   parts are not independent observations.
3. No filtered count: `favorites` is a stored column kept by the model.
4. No boolean expression: "favorited" is a reply-rows part over `user`.
5. Row keys the API does not expose must be passed in as arguments (`mark`).
6. No way to reset a target: the adapter creates fresh users and articles for
   every case and strips a random suffix when observing.
7. Not modelled: timestamps, slug generation, tokens, description, body, tags,
   following, list endpoints.

## Frontend: the Angular article page

angular-realworld-example-app a7a19c511b0b25aab1d929a4c0fe6ba55aaeff5c, its
spec submodule at 4248dbe, driven by Playwright 1.65.1. No frontend source was
changed for the recording. The app hard-codes the public demo API; the browser
could resolve no host but localhost and API calls were answered from the local
backend.

| Scenario | Published app | With `frontend/angular-fix.patch` |
| --- | --- | --- |
| favorite, then unfavorite | matches | matches |
| anonymous click goes to /register, sends nothing | matches | matches |
| author has no button (model refuses the click) | agree | agree |
| anonymous reads a favorited article, Nitro | matches | matches |
| anonymous reads a favorited article, Go | mismatch (backend bug) | mismatch |
| count changed elsewhere before the click | mismatch | matches |
| two clicks while the request is held | mismatch | matches |

(Failure scenarios and the third variant are below.)

Results are the same on both backends except where named.

### Double click leaves the page wrong (frontend bug)

While a favorite request is pending the button only gets a `disabled` CSS
class. For a `<button>` the theme changes cursor and opacity, not pointer
events, and `toggleFavorite` does not check `isSubmitting`. A second click
sends a second request. Each response then flips the local state relative to
what it currently shows, so after both the page says "Favorite Article (0)"
while the server has the article favorited with count 1. A reload corrects it.
Seen with the first response held; how often a real user meets it depends on
latency.

### The count is computed in the browser

The app adds or subtracts 1 and ignores the reply. If someone else favorited
after the page loaded, the page shows 1 while the reply and server say 2. This
may be a deliberate optimistic update; the model says the page should show the
reply's count.

The patch (ignore clicks while submitting; take favorited and count from the
reply) is a control for these two findings.

### Failure cases and what the link adds (second pass)

The first judge built the page's replies from the HTTP status and the backend's
count, so the link compared the backend with itself and found nothing on its
own. Now the page's history comes from the screen: after a reply or failure
reaches the page, whichever response command the page model admits for that
screen is what the page "said", and success carries the count on screen.
Verdicts were predicted in `frontend/PREDICTIONS.md` and committed before the
failure scenarios ran. All 60 judged runs (3 variants, 2 backends, 10
scenarios, not counting the allowed-action check) came out as predicted,
including the Go anonymous read, which no frontend patch changes.

| Scenario | Published | + angular-fix | + fix + refetch | Found by |
| --- | --- | --- | --- | --- |
| count changed elsewhere | mismatch | matches | matches | link only |
| reply lost after the backend committed | mismatch | mismatch | matches | link only |
| two clicks while pending | mismatch | matches | matches | page model |
| connection dropped before the backend | unresolved | unresolved | unresolved | |
| 500 without reaching the backend | unresolved | unresolved | unresolved | |
| no reply ever | unresolved | unresolved | unresolved | |
| request delivered twice | matches | matches | matches | |

* **Lost reply.** The backend saved the favorite, the page silently went back to
  "not favorited". Each side's cases are admitted by its own model; only the
  link sees the contradiction. `frontend/angular-refetch.patch` reads the article
  again after a failed request, and then it matches.
* Treating that screen as a claim of failure is a model choice: the intended
  page either shows the server's state or says it is unsure.
* Dropped and 500 cases stay unresolved even for a truthful page, because no
  backend invocation is recorded and absence proves nothing. As recorded here,
  capcov cannot confirm a correct failure message.
* Redelivery exercises only the harmless case. With an idempotent backend model
  a second commit is already refused case by case, so the link's
  "duplicate commit" rule was never reached.
* Not covered: 401 and 404 replies (the app logs out or shows nothing, and the
  page model has no way to see a refusal's reason).

### How it was judged, and what that is worth

* `ui.ops` states intended behaviour for what the page shows after a response,
  and the app's own rules for what is allowed (no button for the author;
  anonymous click navigates).
* One recorder produces both histories, so they are not independent. It assigns
  the request key; HTTP carries none.
* The recorder forwards favorite calls one at a time. In the double-click case
  the requests overlap in the browser; capcov judges the recorder's
  serialization of them.
* Row keys, row order and effect order are filled in, as for the backend.
* Neither patch has had Angular's unit tests run, and neither was sent upstream.
* Not covered: the article list buttons, auth changes while on the page.

### Awkward in capcov

8. `reply-rows` cannot feed caller arguments, so the linked check cannot pass
   the backend's `favorited` flag to the page. The anonymous-read case is judged
   by the page model alone.
9. A response command may serve only one arm of one request, so refused,
   failed and unsure are written twice.
10. Updating a field to its current value emits an effect the observer cannot
    see; the page model guards every update with a `choose`.
11. The page model must be told about a refused click: the recorder reports an
    ignored click as `rejected`.
12. A response command that is not admitted also reports its invocation as
    having no observed response, which reads like a second fault. Now marked
    with `unaccepted_response_event` (merged in pyrex41/capcov #37, which
    also makes a refused model say why: item 1).

## Not done

Article lists, feeds, comments, follow, and failure responses.
