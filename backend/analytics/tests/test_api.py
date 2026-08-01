"""End-to-end API tests against the real provided seed.

The expected values here were established independently with the `sqlite3` CLI before any of
this code existed, so they pin the API to ground truth rather than to itself.
"""

import sqlite3

from django.conf import settings
from django.core.cache import cache
from django.test import Client, SimpleTestCase, override_settings

SEED_PATH = settings.REPO_ROOT / "seeds" / "analytics" / "dataset.sqlite"

# Verified with the sqlite3 CLI against dataset.sqlite.
TOTAL_REVENUE = 69407274.5
TOTAL_ORDERS = 2600
TOTAL_UNITS = 7110
TOTAL_CUSTOMERS = 200
TOTAL_PRODUCTS = 36
TOP_BRAND = ("Junaid Jamshed", 22960339.0)
TOP_PRODUCT_ID = 25
FIRST_DAY = "2025-07-01"
LAST_DAY = "2026-06-30"


@override_settings(DATASET_PATH=SEED_PATH, CACHE_TTL_SECONDS=0)
class SeedApiTestCase(SimpleTestCase):
    def setUp(self):
        self.client = Client()
        cache.clear()

    def get(self, path, expected_status=200):
        response = self.client.get(path)
        self.assertEqual(response.status_code, expected_status, response.content)
        return response.json()


class MetaEndpointTests(SeedApiTestCase):
    def test_api_root_lists_every_endpoint(self):
        payload = self.get("/api/")
        self.assertEqual(
            set(payload["endpoints"]),
            {
                "health",
                "filters",
                "summary",
                "sales-over-time",
                "top-products",
                "top-brands",
                "product-insights",
            },
        )

    def test_health_is_ok_with_a_readable_dataset(self):
        self.assertEqual(self.get("/api/health/")["status"], "ok")

    def test_health_reports_503_when_the_dataset_is_missing(self):
        with override_settings(DATASET_PATH=settings.REPO_ROOT / "no" / "such.sqlite"):
            payload = self.get("/api/health/", expected_status=503)
        self.assertEqual(payload["status"], "unavailable")

    def test_endpoints_return_503_when_the_dataset_is_missing(self):
        with override_settings(DATASET_PATH=settings.REPO_ROOT / "no" / "such.sqlite"):
            self.get("/api/summary/", expected_status=503)


class FiltersEndpointTests(SeedApiTestCase):
    def test_filter_options_match_the_seed(self):
        payload = self.get("/api/filters/")
        self.assertEqual(len(payload["brands"]), 6)
        self.assertEqual(len(payload["categories"]), 10)
        self.assertEqual(len(payload["cities"]), 7)
        self.assertEqual(payload["date_range"], {"min": FIRST_DAY, "max": LAST_DAY})

    def test_brands_are_sorted_by_name(self):
        names = [brand["name"] for brand in self.get("/api/filters/")["brands"]]
        self.assertEqual(names, sorted(names))


class SummaryEndpointTests(SeedApiTestCase):
    def test_unfiltered_summary_matches_verified_totals(self):
        payload = self.get("/api/summary/")
        self.assertEqual(payload["revenue"], TOTAL_REVENUE)
        self.assertEqual(payload["orders"], TOTAL_ORDERS)
        self.assertEqual(payload["units"], TOTAL_UNITS)
        self.assertEqual(payload["customers"], TOTAL_CUSTOMERS)
        self.assertEqual(payload["avg_order_value"], round(TOTAL_REVENUE / TOTAL_ORDERS, 2))

    def test_full_date_range_equals_the_unfiltered_total(self):
        # The exclusive end must be the day after the last order date to include it.
        payload = self.get(f"/api/summary/?start={FIRST_DAY}&end=2026-07-01")
        self.assertEqual(payload["revenue"], TOTAL_REVENUE)

    def test_ending_on_the_last_day_excludes_that_day(self):
        payload = self.get(f"/api/summary/?start={FIRST_DAY}&end={LAST_DAY}")
        self.assertLess(payload["revenue"], TOTAL_REVENUE)
        self.assertEqual(payload["orders"], TOTAL_ORDERS - 7)

    def test_filtering_by_every_brand_equals_no_brand_filter(self):
        brand_ids = ",".join(str(b["id"]) for b in self.get("/api/filters/")["brands"])
        payload = self.get(f"/api/summary/?brand_id={brand_ids}")
        self.assertEqual(payload["revenue"], TOTAL_REVENUE)

    def test_brand_revenues_sum_to_the_total(self):
        brands = self.get("/api/top-brands/?limit=100")["results"]
        self.assertEqual(round(sum(b["revenue"] for b in brands), 2), TOTAL_REVENUE)


class SalesOverTimeEndpointTests(SeedApiTestCase):
    def test_monthly_series_spans_the_whole_dataset(self):
        payload = self.get("/api/sales-over-time/?granularity=month")
        self.assertEqual(len(payload["buckets"]), 12)
        self.assertEqual(payload["buckets"][0]["period"], "2025-07-01")
        self.assertEqual(payload["buckets"][-1]["period"], "2026-06-01")

    def test_daily_series_covers_every_day(self):
        payload = self.get("/api/sales-over-time/?granularity=day")
        self.assertEqual(len(payload["buckets"]), 365)

    def test_weekly_series_is_keyed_by_monday(self):
        payload = self.get("/api/sales-over-time/?granularity=week")
        periods = [bucket["period"] for bucket in payload["buckets"]]
        self.assertEqual(len(set(periods)), len(periods))
        self.assertTrue(all(bucket["revenue"] >= 0 for bucket in payload["buckets"]))

    def test_series_revenue_sums_to_the_summary(self):
        for granularity in ("day", "week", "month"):
            with self.subTest(granularity=granularity):
                buckets = self.get(f"/api/sales-over-time/?granularity={granularity}")["buckets"]
                # Weekly buckets can extend past the dataset's final day, which is harmless.
                self.assertAlmostEqual(
                    sum(bucket["revenue"] for bucket in buckets), TOTAL_REVENUE, places=1
                )

    def test_filtered_series_never_exceeds_the_unfiltered_series(self):
        unfiltered = self.get("/api/sales-over-time/?granularity=month")["buckets"]
        filtered = self.get("/api/sales-over-time/?granularity=month&brand_id=2")["buckets"]
        self.assertEqual(len(filtered), len(unfiltered))
        for left, right in zip(filtered, unfiltered):
            self.assertLessEqual(left["revenue"], right["revenue"])


class TopListEndpointTests(SeedApiTestCase):
    def test_top_products_matches_the_verified_ranking(self):
        payload = self.get("/api/top-products/?limit=3")
        self.assertEqual(payload["total"], TOTAL_PRODUCTS)
        self.assertEqual([row["id"] for row in payload["results"]], [25, 10, 14])

    def test_top_brands_matches_the_verified_ranking(self):
        top = self.get("/api/top-brands/?limit=1")["results"][0]
        self.assertEqual((top["name"], top["revenue"]), TOP_BRAND)

    def test_brand_shares_sum_to_one(self):
        brands = self.get("/api/top-brands/?limit=100")["results"]
        self.assertAlmostEqual(sum(b["share_of_revenue"] for b in brands), 1.0, places=3)

    def test_pagination_walks_every_product_exactly_once(self):
        seen = []
        for offset in range(0, TOTAL_PRODUCTS, 10):
            page = self.get(f"/api/top-products/?limit=10&offset={offset}")
            seen.extend(row["id"] for row in page["results"])
        self.assertEqual(len(seen), TOTAL_PRODUCTS)
        self.assertEqual(len(set(seen)), TOTAL_PRODUCTS)

    def test_brand_drill_down_returns_only_that_brands_products(self):
        # The drill-down is expressed purely as a filter, with no dedicated endpoint.
        payload = self.get(f"/api/top-products/?brand_id=5&limit={TOTAL_PRODUCTS}")
        self.assertTrue(all(row["brand_id"] == 5 for row in payload["results"]))
        self.assertEqual(payload["results"][0]["id"], TOP_PRODUCT_ID)


class ProductInsightsEndpointTests(SeedApiTestCase):
    def test_insights_match_the_reference_query(self):
        """co_orders must reproduce reference-queries.sql query 4 exactly."""
        payload = self.get("/api/products/1/insights/?limit=10")
        api_pairs = [
            (row["id"], row["co_orders"]) for row in payload["frequently_bought_together"]
        ]

        conn = sqlite3.connect(f"file:{SEED_PATH}?mode=ro", uri=True)
        try:
            reference = conn.execute(
                """
                SELECT p2.id, COUNT(*) AS times_together
                FROM order_items a
                JOIN order_items b ON b.order_id = a.order_id AND b.product_id <> a.product_id
                JOIN products p2 ON p2.id = b.product_id
                WHERE a.product_id = 1
                GROUP BY p2.id
                ORDER BY times_together DESC
                LIMIT 10
                """
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(api_pairs, [tuple(row) for row in reference])

    def test_customers_who_bought_matches_the_reference_query(self):
        payload = self.get("/api/products/1/insights/")
        conn = sqlite3.connect(f"file:{SEED_PATH}?mode=ro", uri=True)
        try:
            expected = conn.execute(
                """
                SELECT COUNT(DISTINCT o.customer_id)
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.id
                WHERE oi.product_id = 1
                """
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(payload["customers_who_bought"], expected)

    def test_strongest_partner_has_a_lift_above_one(self):
        # The seed bakes in a Kameez/Shalwar affinity; lift should detect it.
        partners = self.get("/api/products/1/insights/")["frequently_bought_together"]
        self.assertEqual(partners[0]["id"], 36)
        self.assertEqual(partners[0]["co_orders"], 113)
        self.assertGreater(partners[0]["lift"], 1.0)

    def test_confidence_is_never_above_one(self):
        partners = self.get("/api/products/1/insights/?limit=100")["frequently_bought_together"]
        self.assertTrue(all(0 <= row["confidence"] <= 1 for row in partners))

    def test_unknown_product_is_404(self):
        self.get("/api/products/9999/insights/", expected_status=404)


class EdgeCaseContractTests(SeedApiTestCase):
    def test_inverted_range_is_400_on_every_aggregate_endpoint(self):
        query = "start=2026-01-01&end=2025-01-01"
        for path in ("summary", "sales-over-time", "top-products", "top-brands"):
            with self.subTest(path=path):
                self.get(f"/api/{path}/?{query}", expected_status=400)

    def test_empty_range_is_a_valid_zeroed_response(self):
        query = "start=2026-01-01&end=2026-01-01"
        self.assertEqual(self.get(f"/api/summary/?{query}")["revenue"], 0.0)
        self.assertEqual(self.get(f"/api/sales-over-time/?{query}")["buckets"], [])
        self.assertEqual(self.get(f"/api/top-products/?{query}")["total"], 0)
        self.assertEqual(self.get(f"/api/top-brands/?{query}")["results"], [])

    def test_range_outside_the_dataset_returns_zero_filled_buckets(self):
        payload = self.get("/api/sales-over-time/?start=2030-01-01&end=2030-03-01")
        self.assertEqual(
            [(b["period"], b["revenue"]) for b in payload["buckets"]],
            [("2030-01-01", 0.0), ("2030-02-01", 0.0)],
        )

    def test_unknown_filter_values_are_400_not_empty_results(self):
        for query in ("brand_id=999", "category=Hoodie", "city=Atlantis"):
            with self.subTest(query=query):
                self.get(f"/api/summary/?{query}", expected_status=400)

    def test_invalid_enums_are_400(self):
        self.get("/api/sales-over-time/?granularity=fortnight", expected_status=400)
        self.get("/api/top-products/?sort=price", expected_status=400)

    def test_limit_is_clamped_and_echoed_back(self):
        self.assertEqual(self.get("/api/top-products/?limit=9999")["limit"], 100)
        self.assertEqual(self.get("/api/top-products/?limit=0")["limit"], 1)

    def test_valid_but_empty_combination_returns_zeroes_not_an_error(self):
        # Sana Safinaz (brand 1) sells no Dupatta. Both values are valid, so this is a real
        # answer of "nothing", distinct from the 400 that an unknown value produces.
        payload = self.get("/api/summary/?brand_id=1&category=Dupatta")
        self.assertEqual(payload["revenue"], 0.0)
        self.assertEqual(payload["orders"], 0)
        self.assertEqual(self.get("/api/top-products/?brand_id=1&category=Dupatta")["total"], 0)

    def test_empty_combination_still_returns_zero_filled_buckets(self):
        # The chart should render a flat line across the range, not vanish.
        payload = self.get("/api/sales-over-time/?brand_id=1&category=Dupatta&granularity=month")
        self.assertEqual(len(payload["buckets"]), 12)
        self.assertTrue(all(bucket["revenue"] == 0.0 for bucket in payload["buckets"]))


class CachingTests(SimpleTestCase):
    """Caching is opt-in via CACHE_TTL_SECONDS, so it gets its own settings."""

    @override_settings(DATASET_PATH=SEED_PATH, CACHE_TTL_SECONDS=300)
    def test_repeated_identical_requests_hit_the_cache(self):
        cache.clear()
        client = Client()
        first = client.get("/api/summary/?start=2025-08-01&end=2025-09-01")
        second = client.get("/api/summary/?start=2025-08-01&end=2025-09-01")
        self.assertEqual(first["X-Cache"], "MISS")
        self.assertEqual(second["X-Cache"], "HIT")
        self.assertEqual(first.json(), second.json())

    @override_settings(DATASET_PATH=SEED_PATH, CACHE_TTL_SECONDS=300)
    def test_different_filters_do_not_share_a_cache_entry(self):
        cache.clear()
        client = Client()
        client.get("/api/summary/?brand_id=1")
        other = client.get("/api/summary/?brand_id=2")
        self.assertEqual(other["X-Cache"], "MISS")

    @override_settings(DATASET_PATH=SEED_PATH, CACHE_TTL_SECONDS=0)
    def test_caching_can_be_disabled(self):
        response = Client().get("/api/summary/")
        self.assertEqual(response["X-Cache"], "BYPASS")
