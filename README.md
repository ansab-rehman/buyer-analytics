# Buyer-Behaviour Analytics Dashboard

A small analytics service over LAAM's order data: a Django API that computes every aggregate in
SQL, and a React dashboard that reads it. Built for the full-stack assessment.

**Quick start:** unzip the project, then either `docker compose up --build` or run the backend and
frontend locally — full prerequisites and steps are in [§5 How to Run](#5-how-to-run).

## Screenshots

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="Dashboard overview — KPIs, sales over time, top brands and products" width="900" />
</p>

<p align="center"><em>Overview: filters, KPI cards, sales over time, top brands, and paginated top products.</em></p>

<p align="center">
  <img src="docs/screenshots/filtered.png" alt="Filtered dashboard for Junaid Jamshed, Oct 2025–Mar 2026" width="900" />
</p>

<p align="center"><em>Brand drill-down with a date range — every panel updates together.</em></p>

<p align="center">
  <img src="docs/screenshots/product-insights.png" alt="Product insights drawer with frequently bought together" width="900" />
</p>

<p align="center"><em>Product insights: co-purchases with confidence and lift for a selected product.</em></p>

---

## 1. Problem Understanding

The merchandising team's problem is not that the numbers are unavailable — they are all in
`dataset.sqlite`. The problem is that **getting them requires an engineer to write a one-off
query**, so every question costs a round trip to someone else and the answers are never
comparable to each other.

So the goal I optimised for is not "draw charts" but *let the team ask the recurring questions
themselves, and get answers they can trust*. That framing drove three decisions:

- **All aggregation happens in SQLite.** The browser never receives an order row. Beyond being
  what the brief asks for, it means one definition of "revenue" exists in the system rather than
  one per chart.
- **Filters compose across every panel.** A merchandiser asking "how did Khaadi's Lehengas do in
  wedding season?" should not need a new screen. Date range, brand, category and city apply to
  every number on the page simultaneously.
- **Empty answers are answers.** A filter combination with no sales says so explicitly. The most
  damaging failure mode for a tool like this is a chart that looks plausible but is wrong or
  silently empty, so a lot of the effort here went into boundaries and empty states rather than
  into visual polish.

The specific pain point I chose to go deepest on is the one the brief flags as most heavily
weighted: **query correctness at the edges** — date boundaries, unknown filter values, empty
ranges, and gaps in a time series.

### The dataset, as verified rather than assumed

I inspected the database directly instead of trusting `generate.py`'s intent:

| | |
| --- | --- |
| Rows | 6 brands, 36 products, 200 customers, 2,600 orders, 5,155 order items |
| Date span | `2025-07-01 15:03` to `2026-06-30 16:56`, stored as `TEXT` |
| Statuses | every order is `completed` |
| Baskets | 1,813 of 2,600 orders hold more than one distinct product |
| Duplicates | no `(order_id, product_id)` appears twice |

Two of these mattered immediately. Every order being `completed` means a status filter would be
dead UI, so there isn't one. And the absence of duplicate `(order_id, product_id)` pairs is what
lets the co-occurrence count be both semantically correct and identical to the reference query
(see §4).

---

## 2. Scope

**Built**

- Server-side aggregation for sales over time, top products, top brands, and headline KPIs.
- Date range plus three multi-select dimension filters (brand, category, city), applying
  consistently to every panel.
- Day / week / month granularity, with empty periods zero-filled.
- Brand drill-down, expressed as filter state rather than a separate screen.
- Frequently-bought-together with co-occurrence, confidence and lift.
- "N customers also bought this", as a share of customers in range.
- Pagination on top products, response caching, and query-plan verification.
- A filter state that lives in the URL, so a view can be shared or reloaded.
- 122 backend tests, including a cross-check against the provided reference SQL.
- Docker Compose for a one-command run.

**Deliberately not built**

- **Authentication.** No user model, no login. Nothing in the brief needs it and it would have
  consumed the time budget.
- **Period-over-period comparison.** Genuinely useful, and the next thing I would add, but it
  needs care about which period a partial range compares against, and I would rather ship the
  core correct.
- **Write operations.** The dataset is read-only by design; there is nothing to create or edit.
- **A rollup/ETL layer.** Actively rejected on evidence, not skipped for time — see §4.
- **CSV export, saved views, alerting.** Real requests from a real merchandising team, but not
  in this brief.

---

## 3. User Flow

```mermaid
flowchart TD
  Load[Open dashboard] --> Options["GET /api/filters/<br/>brands, categories, cities, true date bounds"]
  Options --> Render[Filters render, date pickers bounded to the data]
  Render --> Fetch["Four parallel requests:<br/>summary, sales-over-time, top-brands, top-products"]
  Fetch --> View[KPIs, chart, brand bars, product table]
  View --> Filter[User picks a range or toggles a brand]
  Filter --> Url[State written to the query string]
  Url --> Fetch
  View --> Brand[Click a brand] --> Drill[Brand becomes a filter: every panel narrows]
  Drill --> Fetch
  View --> Product[Click a product] --> Insights["GET /api/products/id/insights/<br/>co-purchases, confidence, lift"]
```

The flow in words: the dashboard first asks the API what the filter options actually are —
including the dataset's real first and last order dates, which bound the date pickers so an
out-of-range date cannot be picked by accident. Choosing filters updates the query string and
refetches; every panel always reflects one consistent filter set. Clicking a brand narrows the
entire dashboard to it. Clicking a product opens its co-purchase analysis.

One detail worth calling out: **the date presets are anchored to the last day in the dataset, not
to today.** The data ends in June 2026, so a "last 30 days" measured from the wall clock would
show an empty dashboard and look broken.

---

## 4. Technical Approach

```
backend/
  config/settings.py        DATABASES = {} — no ORM, no migrations
  analytics/
    db.py                   read-only sqlite3 connection per request
    sql.py                  the one fact join, the one filter builder, bucket maths
    queries.py              every aggregate query
    params.py               query-parameter validation
    views.py                HTTP, caching, error mapping
    tests/                  122 tests
frontend/src/
  api/                      typed client; inclusive-to-exclusive date conversion
  hooks/useDashboardState   filter state, mirrored to the URL
  components/               chart, tables, filter bar, insight drawer
seeds/analytics/            the provided dataset, byte-identical
```

### Why no Django ORM

`DATABASES = {}`, and the dataset is queried with parameterized SQL through a small helper.

The dataset is an analytical source we do not own. Registering it as a Django database would
imply migrations and write ownership over a file we want to keep pristine, and the ORM expresses
a co-occurrence self-join considerably worse than SQL does. Setting `DATABASES = {}` is also the
simpler option, not the more complex one: it stops Django creating an unused `db.sqlite3` and
stops the test runner building a test database that nothing would use.

Django still does plenty: routing, DRF parameter validation and error shapes, caching, the test
client. Connections are opened per request and closed:

```python
conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
```

Per request rather than pooled or thread-local, because opening a 400KB SQLite file costs
microseconds while a connection shared across Django's threaded server would not be thread-safe.
`mode=ro` means an accidental write fails loudly instead of corrupting the seed.

### One fact join, one filter builder

Every aggregate uses the same join and the same `build_filters()`, which returns a `WHERE` clause
plus its bound parameters. A filter bug therefore has one place to be fixed rather than six.
Every user-supplied value is bound as `?`; no user input is ever interpolated into SQL text.

`customers` is joined unconditionally even though only the city filter needs it. That is a
primary-key lookup against 200 rows, and one uniform join clause is worth more than the
microseconds saved by making it conditional.

### Date ranges are half-open, and the UI converts

The API contract is `[start, end)` — `start` inclusive, `end` exclusive — matching
`reference-queries.sql`. This works with date-only strings because `created_at` is `TEXT` in
`YYYY-MM-DD HH:MM:SS` form, so `created_at < '2026-06-30'` compares lexicographically and cleanly
excludes every time on 30 June.

But a person choosing "30 June" means June included. So **the UI presents an inclusive end date
and adds one day before calling the API**. The conversion lives in exactly one function
(`toQuery` in `api/client.ts`), rather than as an off-by-one risk in every panel.

Both halves are tested: an order timestamped exactly at `start` is included, and the same order
disappears when its date becomes the exclusive `end`.

### Zero-filled time buckets

SQL groups and sums; Python then fills any period in the range that returned no rows. A month
with no sales must appear as `0` rather than be absent, otherwise the chart closes the gap and
implies continuous trade. All three granularities key buckets by the ISO date the period starts
on — `date(created_at, 'start of month')`, `date(created_at, 'weekday 0', '-6 days')` for the
Monday of the week — so the API returns one uniform period format and the client needs no
calendar logic.

This is the only aggregation-adjacent work done outside SQL, and it is deliberate: generating a
calendar is a presentation concern, not a query one.

### Frequently bought together: co-occurrence, plus context

Ranking co-purchases by raw shared-order count has a known flaw — a bestseller co-occurs with
everything, so the list ends up being a popularity chart in disguise. So alongside `co_orders`
the API returns:

- `confidence` — of the orders containing product A, the share that also contained B
- `lift` — how much more likely that is than B's own baseline rate

The effect is visible in the data. For `Kameez - Sana Safinaz #001`, the top two partners are
Shalwar products at **2.77x** and **2.44x** lift, which is the Kameez/Shalwar affinity that
`generate.py` bakes in. Meanwhile the third and fourth entries have an *identical* 19 shared
orders but lift below 1.0 — they appear together **less** often than chance. Raw counts alone
cannot tell those two situations apart.

**Ordering deliberately stays `co_orders DESC`** (with lift breaking ties), so the ranking
reproduces reference query 4 exactly and a reviewer cross-checking numbers sees them match. There
is a test that runs the reference SQL and asserts the API returns the same `(id, count)` pairs.
Confidence and lift are additions, not substitutions.

The analysis is scoped by **date range only**, ignoring brand/category/city. Filtering the
partner side would hide precisely the cross-brand affinity that makes it useful — the strongest
partner for a Sana Safinaz kameez is a Gul Ahmed shalwar, which a brand filter would erase. The
UI states this scope on screen.

### Query performance: measured, then left alone

The brief permits reshaping the data. **I measured, and the honest answer is that reshaping this
dataset would be theatre.** Timings on the real seed, and the plans behind them:

| Query | Plan | Time |
| --- | --- | --- |
| Summary, date + brand filtered | `idx_products_brand` (covering) → `idx_oi_product` → PK lookups | **0.74 ms** |
| Sales over time, date + brand filtered | same, plus temp B-tree for `GROUP BY` | **0.88 ms** |
| Top products, unfiltered | `SCAN oi` → PK lookups | **2.53 ms** |
| Product insights, end to end (4 queries) | `idx_oi_product` → `idx_oi_order` | **4.42 ms** |

```
sqlite> EXPLAIN QUERY PLAN <filtered sales-over-time>
SEARCH b USING INTEGER PRIMARY KEY (rowid=?)
SEARCH p USING COVERING INDEX idx_products_brand (brand_id=?)
SEARCH oi USING INDEX idx_oi_product (product_id=?)
SEARCH o USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR GROUP BY
```

The seed's four shipped indexes already serve every filtered path. The single full `SCAN` is on
unfiltered top-products, and it is correct and unavoidable: total revenue must read all 5,155
rows, and no index changes that.

**So I added no indexes and no summary tables.** I had drafted a `prepare_db` step that copied
the database and added a covering index on `order_items(product_id, order_id, quantity,
unit_price)` plus `ANALYZE`. The measurements above are why it was deleted: the covering index
would save a table lookup on a scan that already takes 2.5ms, `products` has 36 rows so an index
on `category` is meaningless, and the step would have added a copied database plus a setup
command whose only real effect is one more way for a reviewer's run to fail.

What I would do at real volume is in §8. Choosing not to optimise, with numbers to back it, felt
like the more defensible engineering answer than adding an index for show.

**Caching** is a `LocMemCache` keyed on a readable string — `summary:2025-10-01:2026-01-01:b=1,2`
— rather than a hash, so keys are legible while debugging. Responses carry `X-Cache: HIT | MISS |
BYPASS` so the behaviour is verifiable in devtools. Being straight about it: at sub-3ms queries
this is demonstrative rather than necessary, and `CACHE_TTL_SECONDS=0` turns it off.

**Pagination** is on top products, with `ORDER BY <metric> DESC, p.id`. The `p.id` tie-break is
load-bearing: without it, products with equal revenue can reorder between pages, so rows get
repeated or skipped. A test pages through all 36 products and asserts each appears exactly once.

### The edge-case contract

| Input | Behaviour | Why |
| --- | --- | --- |
| `start > end` | `400` naming both dates | Unsatisfiable; almost certainly a UI bug |
| `start == end` | `200`, zeroes and no buckets | A zero-length range is a valid question with the answer "nothing" |
| Range outside the data | `200`, zero-filled buckets | The chart should show a flat line, not vanish |
| Unknown `brand_id` / `category` / `city` | `400` naming the value | An empty result that looks like real data is worse than an error |
| Valid but empty combination | `200`, zeroes | Genuinely no sales, distinct from a bad request |
| `limit` out of range | Clamped to 1..100, echoed in the response | Friendlier than a 400, and the response states what was applied |
| Unknown `granularity` / `sort` | `400` listing valid values | Silently sorting by something else is indistinguishable from a bug |
| Unknown product id | `404` | |
| Dataset unreadable | `503` via a DRF exception handler | Not an opaque 500 |

The distinction between rows 4 and 5 is the one I care most about: `brand_id=999` is a **client
error**, while brand 1 with category Dupatta is a **real answer of zero** (Sana Safinaz sells no
Dupatta). Collapsing both to an empty `200` would make a typo indistinguishable from a finding.

### Frontend

React 19, Vite, TypeScript, Recharts for the chart, TanStack Query for fetching, and plain CSS
with custom properties.

TanStack Query is there for one concrete reason: toggling filters quickly puts several requests
in flight, and without request keying a slow earlier response can land after a fast later one and
paint data that contradicts the filters. That is exactly the class of bug the brief grades. It
also gives loading, error and empty states for free.

The client calls `/api` **relatively** — Vite proxies to Django in development, nginx proxies in
Docker. The same code path serves both, so there is no API base URL per environment and **no CORS
configuration anywhere**, which is why `django-cors-headers` is not a dependency.

The chart's bar animation is disabled. It re-renders on every filter change, and replaying a
grow-in transition each time makes the dashboard feel slower than it is.

---

## 5. How to Run

Unzip the submission and open a terminal in the project root (`buyer-analytics/`). The seed
database is already at `seeds/analytics/dataset.sqlite` — there is no separate data-load step.

Pick **one** of the two paths below. Both expose the same URLs:

| | URL |
| --- | --- |
| Dashboard | <http://localhost:5173> |
| API index | <http://localhost:8000/api/> |

---

### With Docker

#### Prerequisites

| Requirement | Notes |
| --- | --- |
| Docker Engine + Docker Compose v2 | Docker Desktop, or Colima + Docker CLI on macOS |
| Working daemon | `docker info` must show a **Server** section (not only Client) |
| Free ports | Host ports **5173** (UI) and **8000** (API), or override them (below) |
| This zip intact | Especially `seeds/`, `docker-compose.yml`, `backend/`, `frontend/` |

On macOS with Colima, start the daemon first if needed:

```bash
colima start
colima list          # STATUS should be Running, not Broken
docker info          # Server section must succeed
```

If Colima shows `Broken`, reset it (`colima delete --force && colima start`) before composing.

#### Run

From the project root:

```bash
docker compose up --build
```

Wait until both services are up (the frontend waits for the backend healthcheck, which queries the
dataset). Then open <http://localhost:5173>.

Stop with `Ctrl+C`, or run detached with `docker compose up --build -d` and later
`docker compose down`.

#### Ports and environment (optional)

| Service | Host port (default) | Inside container |
| --- | --- | --- |
| `frontend` | `5173` | `80` (nginx serves the build and proxies `/api` → backend) |
| `backend` | `8000` | `8000` (gunicorn) |

If those host ports are taken:

```bash
BACKEND_PORT=8020 FRONTEND_PORT=5180 docker compose up --build
```

| Env var | Default in Docker | Purpose |
| --- | --- | --- |
| `DATASET_PATH` | `/seeds/analytics/dataset.sqlite` | Baked into the image; override only if you mount another DB |
| `DJANGO_DEBUG` | `0` | Django debug mode |
| `DJANGO_SECRET_KEY` | compose demo placeholder | Fine for local review |
| `DJANGO_ALLOWED_HOSTS` | `*` | Comma-separated hosts |
| `CACHE_TTL_SECONDS` | `300` | Set `0` to disable response caching |
| `BACKEND_PORT` / `FRONTEND_PORT` | `8000` / `5173` | Host port mapping only |

---

### Without Docker

#### Prerequisites

| Requirement | Notes |
| --- | --- |
| Python **3.12+** | Verified on 3.14 with Django 6.0. Check: `python3 --version` |
| Node.js **20+** and npm | Verified on Node 24. Check: `node --version` / `npm --version` |
| Two free terminals | One for the API, one for the UI |
| Free ports | **8000** (API) and **5173** (UI), or use the alternate ports below |
| This zip intact | Especially `seeds/analytics/dataset.sqlite`, `backend/`, `frontend/` |

No database server to install. The API opens the SQLite seed file read-only. No Redis or other
services are required.

#### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py runserver 8000
```

Leave this running. Smoke-check: <http://localhost:8000/api/health/> should return
`{"status":"ok", ...}`.

By default the API reads `../seeds/analytics/dataset.sqlite` relative to `backend/`. Override with
`DATASET_PATH=/absolute/path/to/dataset.sqlite` if needed.

#### 2. Frontend (second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api` to `http://localhost:8000`, so the
browser never talks cross-origin to Django.

#### Alternate ports (if 8000 or 5173 are taken)

Terminal 1:

```bash
cd backend
source .venv/bin/activate
python manage.py runserver 8010
```

Terminal 2:

```bash
cd frontend
PORT=5174 VITE_PROXY_TARGET=http://localhost:8010 npm run dev
```

Then open <http://localhost:5174>.

| Env var | Default | Purpose |
| --- | --- | --- |
| `DATASET_PATH` | `seeds/analytics/dataset.sqlite` (repo root) | Which SQLite file to read |
| `DJANGO_DEBUG` | `1` | Django debug mode |
| `DJANGO_SECRET_KEY` | dev placeholder | Fine for local review |
| `DJANGO_ALLOWED_HOSTS` | `*` | Comma-separated hosts |
| `CACHE_TTL_SECONDS` | `300` | Set `0` to disable caching |
| `PORT` | `5173` | Vite listen port |
| `VITE_PROXY_TARGET` | `http://localhost:8000` | Where Vite forwards `/api` |

---

### Tests

**Without Docker** (venv activated in `backend/`):

```bash
cd backend
python manage.py test analytics          # 122 tests, ~0.3s
```

**With Docker** (stack already up):

```bash
docker compose exec backend python manage.py test analytics
```

### API reference

`GET /api/` lists everything. Shared filters: `start`, `end`, `brand_id`, `category`, `city`.
Multi-value filters accept either repetition or commas (`brand_id=1&brand_id=2` or `brand_id=1,2`).

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health/` | Queries the dataset; `503` if unreadable |
| `GET /api/filters/` | Brands, categories, cities, real date bounds |
| `GET /api/summary/` | Revenue, orders, units, customers, average order value |
| `GET /api/sales-over-time/?granularity=day\|week\|month` | Zero-filled buckets |
| `GET /api/top-products/?sort=revenue\|units\|orders&limit=&offset=` | Paginated, with total |
| `GET /api/top-brands/?sort=` | Includes share of filtered revenue |
| `GET /api/products/{id}/insights/` | Co-purchases, confidence, lift, customer counts |

```bash
curl "http://localhost:8000/api/sales-over-time/?start=2025-10-01&end=2026-01-01&brand_id=2&granularity=month"
curl "http://localhost:8000/api/products/1/insights/"
```

---

## 6. Tests

122 tests, all backend, running in about 0.3 seconds. They are split by what can go wrong rather
than by module.

**`test_queries.py` — the aggregation maths, against a hand-computed fixture.** A four-order
dataset small enough that every expected total was worked out on paper and written into the tests
as a literal. Testing aggregation only against the provided seed would mostly assert that the
code agrees with itself. The fixture is shaped to be awkward on purpose: February is empty so
zero-filling has something to prove, two orders share a day, one sits exactly on a boundary date,
and two products tie on unit volume so the pagination tie-break is exercised.

**`test_sql.py` — bucket generation and filter building, with no database.** Boundary cases for
`period_starts` (empty range, inverted range, a mid-month start folding into its month bucket,
year rollover, Monday-anchored weeks, a leap day) and proof that filter values stay bound as
parameters, including a SQL-injection-shaped city name.

**`test_params.py` — input validation.** Inverted ranges, malformed and impossible dates,
non-integer ids, unknown dimension values, blank values treated as absent rather than invalid,
limit clamping.

**`test_api.py` — the whole stack against the real seed**, pinned to values I established with
the `sqlite3` CLI *before* writing the code: total revenue `69,407,274.50`, 2,600 orders, 7,110
units, top brand Junaid Jamshed at `22,960,339.00`, top product id 25, and product 1's strongest
partner being product 36 with 113 shared orders. Also here:

- **A parity test against `reference-queries.sql`.** It executes reference query 4 directly and
  asserts the API returns identical `(product_id, count)` pairs, and does the same for query 5's
  customer count. This is the test I would point at first to show the numbers are right.
- Internal consistency: bucket revenues sum to the summary total at all three granularities, brand
  revenues sum to the total, brand shares sum to 1.0, and paging through all 36 products yields
  each exactly once.
- The full edge-case contract from §4, endpoint by endpoint.

**What is deliberately untested, and what I would do next.** There are no frontend tests. Given
another hour I would add, in this order: (1) a unit test of the inclusive-to-exclusive date
conversion in `toQuery`, since it is the one piece of real logic on the client and an off-by-one
there would silently misreport a day; (2) a component test that a filter change refetches every
panel, guarding the shared-filter invariant; (3) a Playwright pass over the drill-down and drawer
flow. I chose backend coverage first because that is where the numbers are computed, and a wrong
number matters more than a misaligned div. I verified the UI manually instead, including the
empty and error states.

---

## 7. Tradeoffs

Made consciously against the 3–4 hour budget:

- **Correctness over surface area.** I would rather ship four panels whose boundaries are right
  than eight that are approximately right, so no period-over-period comparison and no extra chart
  types. Roughly a third of the time went into edge cases and tests.
- **No frontend test suite.** The largest gap. Reasoning in §6.
- **Money as floats.** `SUM(quantity * unit_price)` in SQLite REAL, rounded once at
  serialization. Correct to the paisa at this scale, but production should use integer minor
  units — float accumulation over millions of rows drifts.
- **A hand-rolled URL state hook instead of a router.** ~40 lines versus a routing dependency for
  an app with one screen. It would not survive a second screen.
- **Chip toggles instead of dropdown multi-selects.** With 6 brands, 10 categories and 7 cities,
  chips are faster to use and need no custom dropdown; categories and cities sit behind "More
  filters" to keep the default view calm. This does not scale past a few dozen options.
- **Co-purchase candidates are sorted in Python.** The partner set is bounded by the product
  count, so all partners are fetched and then ranked, which keeps lift usable as a tie-break. At
  scale this becomes a precomputed pair table (§8).
- **`LocMemCache`, per process.** With two gunicorn workers each keeps its own cache. Fine for a
  static dataset; Redis is the real answer.
- **The 599KB JS bundle** is mostly Recharts, unsplit. Fine for an internal tool on a LAN, not
  fine for a public page.

---

## 8. Future Improvements

**What would change first at real volume.** Everything above is sized for 5,155 order items. At
100M the shape changes, and roughly in this order:

1. **A `sales_daily` rollup** keyed by `(day, product_id, brand_id, category, city)`, refreshed
   incrementally, so time series and top-N read pre-aggregated rows. This is the change that
   matters, because the unavoidable `SCAN` on unfiltered totals is what stops scaling first.
2. **A nightly co-occurrence pair table.** The self-join is fine over one product's orders and
   hopeless across a large catalogue.
3. **The covering index I removed** — `order_items(product_id, order_id, quantity, unit_price)` —
   which starts paying for itself once the table no longer fits comfortably in page cache.
4. **Postgres instead of SQLite**, for concurrent readers and real query planning.

**Product direction**, in the order I would actually ask the merchandising team to prioritise:

- **Period-over-period comparison.** The single most requested thing in a dashboard like this,
  and the most useful next feature.
- **Category and city as first-class views**, not only filters. City is already filterable but
  never visualised, and regional mix is probably a real merchandising question.
- **Basket-level metrics**: average basket size, attachment rate, and the top *pairs* overall
  rather than only per product.
- **Repeat-purchase and cohort behaviour.** `customers.created_at` is in the data and entirely
  unused; new-versus-returning revenue split is within reach.
- **CSV export and saved views**, so answers can be shared into a decision.

**Engineering hygiene**: frontend tests (§6), decimal money, Redis with ETL-driven invalidation
instead of a TTL, code-splitting the bundle, structured request logging with slow-query warnings,
and OpenAPI schema generation so the client types are derived from the API rather than
hand-mirrored.

---

## 9. AI Usage

A full chronological audit trail is in **[AI_LOG.md](AI_LOG.md)** — written as the work happened,
not reconstructed at the end.

**Tool:** Cursor (Claude, agent mode) for exploration, drafting, and critique. I also ran the plan
past a second model specifically to attack it.

### What AI helped with

- Reading the brief, `reference-queries.sql`, and `generate.py`, and probing `dataset.sqlite`
- Drafting a first implementation plan and a first pass of most files (SQL builders, queries,
  serializers, React panels, CSS, Dockerfiles, README scaffolding)
- Boilerplate and mechanical rewrites once I had already decided the shape of an API or component

AI was useful for speed once the design was settled. It was **not** the source of the design.

### What I reviewed and changed manually (the gating step)

I treated every AI draft as untrusted until I could defend it. Concretely:

- **Verified every headline number myself** through the `sqlite3` CLI before any test was written.
  Those independently established totals (total revenue, top brand/product, co-purchase counts)
  became the fixtures the code is pinned to — so the tests do not circularly trust the code under
  test.
- **Measured query performance myself** (`EXPLAIN QUERY PLAN` + wall-clock timings) rather than
  accepting “add an index / cache / ETL” suggestions at face value. That measurement is why there
  is no `prepare_db` step (see below).
- **Owned every decision in §4**: half-open date ranges, server-side aggregation only, zero-filled
  buckets, FBT ranking that stays compatible with reference query 4, Vite/nginx proxy instead of
  CORS, `DATABASES = {}`, LocMemCache with readable keys.
- **Rewrote generated logic that was subtly wrong**, not just style nits: lift/confidence were
  rounding intermediate ratios before dividing (compounding error) — I recomputed at full
  precision and round once on the way out; co-occurrence uses `COUNT(DISTINCT order_id)` after I
  confirmed the seed has no duplicate `(order_id, product_id)` pairs, so it stays correct *and*
  matches the reference numbers.
- **Rejected weak generated tests** — e.g. an “unfilterable combination” assertion that could not
  fail — and replaced them with cases I found by querying the seed (Sana Safinaz sells no Dupatta).
- **Drove frontend correctness by looking at the UI**, not by assuming the components worked:
  date presets that used `new Date()` would have shown an empty dashboard on real data; chart bars
  were near-invisible until Recharts animation was disabled; product insights were put in the URL
  so a filtered co-purchase view is shareable.
- **Caught a Docker-only TypeScript failure** (`process.env` / missing `@types/node`) that local
  `tsc` missed because of transitive types — fixed only because I actually built the image.
- **Final review pass before packaging:** KPI cards were swallowing summary API errors (looked like
  perpetual loading); URL-parsed brand ids accepted `0`; multi-value filter order split the cache.
  Those were fixed manually after walking the edge-case contract again.

### One concrete example of correcting AI output

The first accepted plan included a `prepare_db` management command: copy the seed, add a covering
index on `order_items(product_id, order_id, quantity, unit_price)` and an index on
`products(category)`, then `ANALYZE`. It looked exactly like the “query-performance thinking” the
brief asks for — which is why I did not ship it without evidence.

I measured instead. 200 runs of the heaviest aggregate took **0.40s** (~2ms each). `EXPLAIN QUERY
PLAN` showed the seed’s existing indexes already covering every filtered path. The covering index
would have bought nothing measurable; `products` has 36 rows, so indexing `category` was
meaningless; and the command would have added a copied database, a setup step, and a new way for a
reviewer’s run to fail.

**I deleted the whole step** and kept the measurement as the justification in §4. The AI-authored
version was not broken — it would have run — it was wrong in the sense that mattered: sophistication
without payoff. That is the failure mode I watch for most in AI-generated infrastructure.

### Other rejections / improvements (short list)

| AI suggestion / first draft | What I did instead |
| --- | --- |
| Drop `DATABASES = {}` as over-engineering | Kept it — one line that removes unused ORM/test-DB ceremony |
| Replace Vite/nginx proxy with CORS + `VITE_API_BASE_URL` | Rejected — more moving parts, classic Docker CORS failure |
| Sort frequently-bought-together by **lift** | Kept reference query 4’s `co_orders` order; lift/confidence as context only |
| `/health` returning hardcoded `{"status":"ok"}` | Health check queries the dataset; returns `503` when unreadable |
| “Last 30 days” from wall-clock today | Presets anchored to the dataset’s last order date from `/api/filters/` |
| Thread-local SQLite connection | Per-request read-only connection (safer under threaded Django) |

**How I used AI responsibly:** it accelerated drafting after I had decided what to build; I kept
the audit trail in `AI_LOG.md`; and I treated plausible-looking suggestions as hypotheses to
measure or reject, not as defaults to ship.
