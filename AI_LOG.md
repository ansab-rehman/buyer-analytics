# AI Activity Log

A running, chronological record of AI-assisted activity on this assignment, written as the
work happened rather than reconstructed afterwards.

**Tool used:** Cursor (Claude, agent mode) for planning, code generation, and review.
**How I worked:** I drove the design decisions and used the agent to explore the dataset,
draft code, and challenge my own choices. Everything below that involved a judgement call was
verified against the actual data with `sqlite3` before it went into the code.

---

## 1. Reading the brief and the dataset

Asked the agent to read `analytics-dashboard.pdf`, `reference-queries.sql`, and `generate.py`,
then inspect `dataset.sqlite` directly rather than trusting `generate.py`'s intent.

Facts established from the database itself (all later assumptions rest on these):

- 6 brands, 36 products, 200 customers, 2,600 orders, 5,155 order items
- `orders.created_at` spans `2025-07-01 15:03:00` to `2026-06-30 16:56:00`, stored as `TEXT`
- every order has `status = 'completed'` — so no status filter is worth building
- 1,813 of 2,600 orders contain more than one distinct product, so there is a real
  market-basket signal to analyse
- the seed already ships four indexes: `idx_oi_order`, `idx_oi_product`,
  `idx_orders_created`, `idx_products_brand`

Verified reference numbers, used later as test fixtures:

| Metric | Value |
| --- | --- |
| Total revenue | 69,407,274.50 |
| Orders / units | 2,600 / 7,110 |
| Top brand | Junaid Jamshed, 22,960,339.00 |
| Top product | id 25, Lehenga - Junaid Jamshed #025 |
| Product 1's strongest partner | product 36, 113 co-orders |

## 2. Planning, and a critique round

I had the agent produce a plan, then deliberately ran it past a second model to attack it.
That produced one change I accepted outright, one I extended further than suggested, and two
I rejected. Details in entries 3 and 4.

## 3. Correction I am most glad about: deleting a fake optimisation

The first draft of the plan included a `prepare_db` management command that would copy the
seed database and add a covering index plus `ANALYZE`:

```sql
CREATE INDEX idx_oi_product_order ON order_items(product_id, order_id, quantity, unit_price);
CREATE INDEX idx_products_category ON products(category);
```

It looked like good "query-performance thinking", which is exactly why it was suspicious. So I
measured instead of assuming — 200 sequential runs of the heaviest aggregate took 0.40s total,
about **2ms per query**, and `EXPLAIN QUERY PLAN` showed the seed's existing indexes were
already being used on every filtered path.

So the index would have bought nothing measurable, `products` has 36 rows which makes an index
on `category` meaningless, and the whole thing would have added a copied database plus a setup
step whose only real effect is a new way for a reviewer's run to fail. **I deleted it entirely**
and kept the measurement as the justification in the README. Choosing not to add the index, with
evidence, is a better answer than adding it.

## 4. Other plan changes from the critique round

Accepted:

- **Dropped thread-local database connections** in favour of opening a read-only connection
  per request. Not for the reason suggested, though — a connection shared across Django's
  threaded server is not just unnecessary, it is unsafe. Opening a 400KB SQLite file costs
  microseconds, so per-request is both simpler and more correct.
- **Dropped a `verify_dataset` management command** as ceremony, while keeping its
  `EXPLAIN QUERY PLAN` output in the README, where it is now load-bearing evidence for the
  decision in entry 3.
- **Simplified cache keys** from a hash to a readable string, so they are legible in a debugger.
- **Added `/api/health/` and an `/api/` endpoint index.** I changed the health check
  suggestion: a check that returns a hardcoded `{"status": "ok"}` cannot fail and is therefore
  useless, so this one runs `SELECT 1` against the dataset and returns 503 if it is unreadable.

Rejected, with reasons:

- **Keeping `DATABASES = {}`.** It was called over-engineering; it is the opposite. One line
  that stops Django creating an unused `db.sqlite3` and stops the test runner building a test
  database. Removing it means *adding* migration configuration back.
- **Keeping the Vite/nginx `/api` proxy.** The alternative — a `VITE_API_BASE_URL` per
  environment plus `django-cors-headers` and CORS settings — is strictly more moving parts and
  invites the classic "works in dev, CORS error in Docker" failure.

## 5. Frequently-bought-together: enriched, not replaced

Reference query 4 ranks co-purchases by raw co-occurrence count. That over-ranks broadly
popular products, because a bestseller co-occurs with everything, so I added `confidence` and
`lift` to make the ranking interpretable.

The correction I made to my own first instinct: I had planned to *sort* by lift. That would
have meant a reviewer cross-checking my output against the supplied SQL would see different
ordering and reasonably assume I had it wrong. Final behaviour keeps `ORDER BY co_orders DESC`
so the ranking reproduces reference query 4 exactly, and treats confidence and lift as
additional columns rather than a replacement.

## 6. Implementation, in build order

I deliberately built the SQL layer first and the presentation last, because the grading weight is
on query correctness. Order was: SQL builders → query functions → tests → HTTP layer → dashboard
→ Docker → docs.

**Query layer.** Agent-generated first pass of `sql.py` and `queries.py` from my specification of
the endpoints. I smoke-tested it against the seed immediately and the aggregates matched the
numbers from entry 1 on the first run, which is the main reason I trusted the rest.

Things I changed in review of the generated code:

- The generated `_expected_buckets` had a leftover no-op expression
  (`bounds[1].replace(day=bounds[1].day) if False else bounds[1]`) and an import buried inside a
  helper function. Removed both.
- The generated lift calculation rounded `confidence` to 4 places and then divided by a
  *separately rounded* baseline, compounding rounding error. Rewritten to compute both ratios at
  full precision and round once each on the way out.
- I chose `COUNT(DISTINCT order_id)` over the reference query's `COUNT(*)` for co-occurrence,
  because it is the semantically correct "orders containing both" and does not double-count if a
  product ever appears twice in one order. Before committing to it I verified there are zero
  duplicate `(order_id, product_id)` pairs in the seed, so the two forms return identical numbers
  here — correctness without breaking parity with the reference query.

**Tests.** I specified the fixture shape (four orders, an empty February, two orders sharing a
day, one exactly on a boundary, a deliberate tie on unit volume) and computed the expected totals
by hand; the agent wrote them up. 58 query/SQL tests passed on the first run, then 122 in total.

One test I rejected from the generated set: an "unfilterable combination" case that hedged with
`assertEqual(...) if payload["revenue"] == 0 else None` — an assertion that cannot fail. I
replaced it by querying the seed to find a genuinely empty-but-valid pair (Sana Safinaz sells no
Dupatta) and asserting hard zeroes plus zero-filled buckets.

**Dashboard.** The two corrections worth recording:

- The generated date presets computed "last 30 days" from `new Date()`. The dataset ends in June
  2026, so on any real run that renders an empty dashboard that looks broken. Presets are now
  anchored to the dataset's last order date, which the API reports in `/api/filters/`.
- I verified the rendered UI with headless Chrome rather than assuming it worked, and the first
  screenshot showed near-invisible chart bars. The cause was Recharts' grow-in animation not
  completing. Disabling animation fixed it and is better behaviour anyway, since the chart
  re-renders on every filter change.

I also added the open product to the URL state while verifying the drawer, which turned a
debugging need into a real feature: co-purchase views are now shareable links.

**Verification I insisted on doing myself rather than trusting:** every aggregate cross-checked
against the `sqlite3` CLI; all 22 edge cases exercised with `curl` against a live server; query
plans and per-query timings measured directly; the UI screenshotted in three states (populated,
filtered, empty).

## 7. Docker, and a bug only the container found

Installed Colima as a CLI-only Docker daemon and actually ran the stack rather than shipping an
unverified Dockerfile.

The container build failed on the first attempt, and the failure was worth having: `vite.config.ts`
references `process.env`, and `tsc` rejected it because `@types/node` was not a declared
dependency. It had passed locally because my `node_modules` tree happened to expose those types
transitively; the container's clean `npm ci` install did not. This is exactly the class of bug
that "it works on my machine" hides, and it is the concrete argument for building the image rather
than just writing one. Fixed by adding `@types/node` as an explicit devDependency.

I also made the host ports overridable (`BACKEND_PORT`, `FRONTEND_PORT`) after discovering that
other services on my machine already held 8000 and 5173 — which meant `localhost` was ambiguous
and I could not trust that I was testing the container rather than an unrelated process.

Verified in the running stack: nginx serves the bundle, container-to-container `/api` proxying
works, the frontend genuinely waits on the backend's healthcheck, cache headers behave, SPA
fallback routing works, all 122 tests pass inside the image, and a `DELETE` against the mounted
dataset is refused with "attempt to write a readonly database" — confirming the `mode=ro`
guarantee holds in the deployed configuration rather than just in theory.

## 8. Honest assessment of where AI helped and where it did not

Most useful: turning decided designs into working code quickly, and exploring the dataset far
faster than I would have by hand.

Least useful, and where all the review effort went: anything requiring judgement about *whether*
something was worth doing. The `prepare_db` index step, sorting co-purchases by lift, and a health
check that could not fail were all plausible-looking suggestions that were wrong for reasons no
amount of code review would surface — they needed measurement, or a view about how a reviewer
would read the output. Two of the four real bugs found (wall-clock date presets, incomplete chart
animation) only showed up because I rendered the UI and looked at it, and one (`@types/node`) only
because I built the container.

## 9. Final packaging review

Before zipping the submission I walked the edge-case contract and the README run instructions
again. Three small correctness/UX gaps I fixed manually:

- KPI cards ignored summary query errors and looked permanently loading on a 400
- URL-parsed brand ids accepted `0` (empty `?brand=`), which then failed validation at the API
- Multi-value filters kept query-string order in cache keys, so identical filter sets could miss

Also rewrote README §5 into explicit **With Docker** / **Without Docker** paths with prerequisites
in each, so a reviewer receiving only the zip can run either way without asking.
