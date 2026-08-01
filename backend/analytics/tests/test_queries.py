"""Aggregation tests against the hand-computable fixture in fixtures.py.

Every expected number below was worked out from the table in that module's docstring, so a
failure here means the SQL is wrong rather than that two pieces of code disagree.
"""

import tempfile
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from analytics import queries
from analytics.sql import Filters

from .fixtures import build_empty_fixture_db, build_fixture_db


class FixtureDataTestCase(SimpleTestCase):
    """Points DATASET_PATH at a freshly built fixture database for the whole class."""

    builder = staticmethod(build_fixture_db)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.dataset_path = Path(cls._tmpdir.name) / "fixture.sqlite"
        cls.builder(cls.dataset_path)
        cls._overridden = override_settings(
            DATASET_PATH=cls.dataset_path, CACHE_TTL_SECONDS=0
        )
        cls._overridden.enable()

    @classmethod
    def tearDownClass(cls):
        cls._overridden.disable()
        cls._tmpdir.cleanup()
        super().tearDownClass()


class SummaryTests(FixtureDataTestCase):
    def test_unfiltered_totals(self):
        # 400 + 250 + 150 + 150 = 950 across 4 orders, 10 units, 2 customers.
        self.assertEqual(
            queries.summary(Filters()),
            {
                "revenue": 950.0,
                "orders": 4,
                "units": 10,
                "customers": 2,
                "avg_order_value": 237.5,
            },
        )

    def test_brand_filter(self):
        # Beta sells only p3: 150 (o3) + 50 (o4) = 200 over 2 orders, 4 units.
        result = queries.summary(Filters(brand_ids=(2,)))
        self.assertEqual((result["revenue"], result["orders"], result["units"]), (200.0, 2, 4))

    def test_category_filter_is_line_level(self):
        # Kurta is p1 only, so orders containing p1 contribute just the p1 lines:
        # 200 (o1) + 100 (o2) + 100 (o4) = 400, across 3 orders.
        result = queries.summary(Filters(categories=("Kurta",)))
        self.assertEqual((result["revenue"], result["orders"], result["units"]), (400.0, 3, 4))

    def test_city_filter_follows_the_ordering_customer(self):
        # Ana is in Lahore and placed o1 (400) and o3 (150).
        result = queries.summary(Filters(cities=("Lahore",)))
        self.assertEqual((result["revenue"], result["orders"], result["customers"]), (550.0, 2, 1))

    def test_combined_filters_intersect(self):
        result = queries.summary(Filters(brand_ids=(1,), cities=("Karachi",)))
        # Bo, Alpha products: o2's p1 (100) + p2 (150) = 250; o4's p1 (100). Total 350.
        self.assertEqual((result["revenue"], result["orders"]), (350.0, 2))


class DateBoundaryTests(FixtureDataTestCase):
    """The half-open [start, end) contract, which is the easiest thing to get wrong."""

    def test_start_is_inclusive(self):
        # o3 sits exactly on 2025-01-31 and must be counted.
        result = queries.summary(Filters(start=date(2025, 1, 31), end=date(2025, 2, 1)))
        self.assertEqual((result["revenue"], result["orders"]), (150.0, 1))

    def test_end_is_exclusive(self):
        # The same order must disappear when 2025-01-31 becomes the exclusive end.
        result = queries.summary(Filters(start=date(2025, 1, 1), end=date(2025, 1, 31)))
        self.assertEqual((result["revenue"], result["orders"]), (650.0, 2))

    def test_end_excludes_the_whole_day_despite_a_time_component(self):
        # o1 is at 09:00 and o2 at 20:00 on 2025-01-10; both are excluded by end=2025-01-10.
        result = queries.summary(Filters(start=date(2025, 1, 1), end=date(2025, 1, 10)))
        self.assertEqual(result["orders"], 0)

    def test_single_day_range_captures_every_time_on_that_day(self):
        result = queries.summary(Filters(start=date(2025, 1, 10), end=date(2025, 1, 11)))
        self.assertEqual((result["revenue"], result["orders"]), (650.0, 2))

    def test_empty_range_returns_zeroes_not_an_error(self):
        result = queries.summary(Filters(start=date(2025, 1, 10), end=date(2025, 1, 10)))
        self.assertEqual(result, queries.EMPTY_SUMMARY)

    def test_range_entirely_outside_the_data_returns_zeroes(self):
        result = queries.summary(Filters(start=date(2030, 1, 1), end=date(2031, 1, 1)))
        self.assertEqual(result["revenue"], 0.0)

    def test_open_ended_start_reaches_the_earliest_order(self):
        result = queries.summary(Filters(end=date(2025, 2, 1)))
        self.assertEqual(result["revenue"], 800.0)

    def test_open_ended_end_reaches_the_latest_order(self):
        result = queries.summary(Filters(start=date(2025, 2, 1)))
        self.assertEqual(result["revenue"], 150.0)


class SalesOverTimeTests(FixtureDataTestCase):
    def test_monthly_buckets_zero_fill_the_empty_month(self):
        result = queries.sales_over_time(Filters(), "month")
        self.assertEqual(result["granularity"], "month")
        self.assertEqual(
            result["buckets"],
            [
                {"period": "2025-01-01", "revenue": 800.0, "orders": 3, "units": 8},
                {"period": "2025-02-01", "revenue": 0.0, "orders": 0, "units": 0},
                {"period": "2025-03-01", "revenue": 150.0, "orders": 1, "units": 2},
            ],
        )

    def test_daily_buckets_cover_every_day_in_range(self):
        result = queries.sales_over_time(
            Filters(start=date(2025, 1, 9), end=date(2025, 1, 12)), "day"
        )
        self.assertEqual([b["period"] for b in result["buckets"]], ["2025-01-09", "2025-01-10", "2025-01-11"])
        self.assertEqual([b["revenue"] for b in result["buckets"]], [0.0, 650.0, 0.0])

    def test_weekly_buckets_are_keyed_by_monday(self):
        result = queries.sales_over_time(
            Filters(start=date(2025, 1, 10), end=date(2025, 2, 1)), "week"
        )
        self.assertEqual(
            [(b["period"], b["revenue"]) for b in result["buckets"]],
            [
                ("2025-01-06", 650.0),
                ("2025-01-13", 0.0),
                ("2025-01-20", 0.0),
                ("2025-01-27", 150.0),
            ],
        )

    def test_empty_range_yields_no_buckets(self):
        result = queries.sales_over_time(
            Filters(start=date(2025, 1, 10), end=date(2025, 1, 10)), "day"
        )
        self.assertEqual(result["buckets"], [])

    def test_range_outside_the_data_still_returns_zero_filled_buckets(self):
        result = queries.sales_over_time(
            Filters(start=date(2030, 1, 1), end=date(2030, 3, 1)), "month"
        )
        self.assertEqual(
            [(b["period"], b["revenue"]) for b in result["buckets"]],
            [("2030-01-01", 0.0), ("2030-02-01", 0.0)],
        )

    def test_bucket_revenue_sums_to_the_summary_revenue(self):
        buckets = queries.sales_over_time(Filters(), "month")["buckets"]
        self.assertEqual(
            round(sum(b["revenue"] for b in buckets), 2), queries.summary(Filters())["revenue"]
        )


class TopProductsTests(FixtureDataTestCase):
    def test_ranked_by_revenue(self):
        result = queries.top_products(Filters(), "revenue", 10, 0)
        self.assertEqual(result["total"], 3)
        self.assertEqual(
            [(r["id"], r["revenue"], r["units"], r["orders"]) for r in result["results"]],
            [(1, 400.0, 4, 3), (2, 350.0, 2, 2), (3, 200.0, 4, 2)],
        )

    def test_ranked_by_units_breaks_ties_on_id(self):
        # p1 and p3 both have 4 units; the id tie-break keeps pagination stable.
        result = queries.top_products(Filters(), "units", 10, 0)
        self.assertEqual([r["id"] for r in result["results"]], [1, 3, 2])

    def test_pagination_reports_the_unpaginated_total(self):
        page = queries.top_products(Filters(), "revenue", 2, 2)
        self.assertEqual(page["total"], 3)
        self.assertEqual([r["id"] for r in page["results"]], [3])

    def test_offset_beyond_the_end_returns_an_empty_page(self):
        page = queries.top_products(Filters(), "revenue", 10, 50)
        self.assertEqual(page["results"], [])
        self.assertEqual(page["total"], 3)

    def test_brand_filter_narrows_both_results_and_total(self):
        result = queries.top_products(Filters(brand_ids=(2,)), "revenue", 10, 0)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["results"][0]["brand"], "Beta")


class TopBrandsTests(FixtureDataTestCase):
    def test_ranked_by_revenue_with_shares(self):
        result = queries.top_brands(Filters(), "revenue", 10)
        self.assertEqual(result["total_revenue"], 950.0)
        self.assertEqual(
            [(r["name"], r["revenue"], r["units"], r["orders"]) for r in result["results"]],
            [("Alpha", 750.0, 6, 3), ("Beta", 200.0, 4, 2)],
        )
        self.assertEqual(result["results"][0]["share_of_revenue"], round(750 / 950, 4))

    def test_shares_are_of_total_revenue_not_of_the_returned_page(self):
        # Limiting to one brand must not inflate its share to 100%.
        result = queries.top_brands(Filters(), "revenue", 1)
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["total_revenue"], 950.0)
        self.assertEqual(result["results"][0]["share_of_revenue"], round(750 / 950, 4))

    def test_shares_sum_to_one_when_all_brands_are_returned(self):
        result = queries.top_brands(Filters(), "revenue", 10)
        self.assertAlmostEqual(sum(r["share_of_revenue"] for r in result["results"]), 1.0, places=3)


class ProductInsightsTests(FixtureDataTestCase):
    def test_co_occurrence_confidence_and_lift(self):
        result = queries.product_insights(1, None, None, 10)
        # p1 appears in o1, o2, o4 -> 3 orders, bought by both customers.
        self.assertEqual(result["orders_containing"], 3)
        self.assertEqual(result["customers_who_bought"], 2)
        self.assertEqual(result["share_of_customers"], 1.0)

        partners = result["frequently_bought_together"]
        self.assertEqual([p["id"] for p in partners], [2, 3])

        # p2 co-occurs in o1 and o2. confidence 2/3; baseline 2 of 4 orders; lift = (2/3)/(1/2).
        self.assertEqual(partners[0]["co_orders"], 2)
        self.assertEqual(partners[0]["confidence"], round(2 / 3, 4))
        self.assertEqual(partners[0]["lift"], round((2 / 3) / (2 / 4), 4))

        # p3 co-occurs in o4 only, and is bought together less often than chance.
        self.assertEqual(partners[1]["co_orders"], 1)
        self.assertEqual(partners[1]["confidence"], round(1 / 3, 4))
        self.assertLess(partners[1]["lift"], 1.0)

    def test_a_product_is_never_its_own_partner(self):
        partners = queries.product_insights(1, None, None, 10)["frequently_bought_together"]
        self.assertNotIn(1, [p["id"] for p in partners])

    def test_limit_applies_after_ranking(self):
        result = queries.product_insights(1, None, None, 1)
        self.assertEqual([p["id"] for p in result["frequently_bought_together"]], [2])

    def test_date_range_scopes_the_co_occurrence(self):
        # Restricted to January, o4 is gone, so p3 is no longer a partner of p1.
        result = queries.product_insights(1, date(2025, 1, 1), date(2025, 2, 1), 10)
        self.assertEqual(result["orders_containing"], 2)
        self.assertEqual([p["id"] for p in result["frequently_bought_together"]], [2])

    def test_product_with_no_co_purchases_returns_an_empty_list(self):
        # In January, p3 only appears in o3, which contains nothing else.
        result = queries.product_insights(3, date(2025, 1, 1), date(2025, 2, 1), 10)
        self.assertEqual(result["orders_containing"], 1)
        self.assertEqual(result["frequently_bought_together"], [])

    def test_empty_range_returns_the_product_with_zeroed_metrics(self):
        result = queries.product_insights(1, date(2025, 1, 1), date(2025, 1, 1), 10)
        self.assertEqual(result["orders_containing"], 0)
        self.assertEqual(result["frequently_bought_together"], [])

    def test_unknown_product_returns_none(self):
        self.assertIsNone(queries.product_insights(999, None, None, 10))


class EmptyDatasetTests(FixtureDataTestCase):
    """A dataset with the right schema and no rows must not crash anything."""

    builder = staticmethod(build_empty_fixture_db)

    def test_date_bounds_are_none(self):
        self.assertIsNone(queries.dataset_date_bounds())

    def test_summary_is_zeroed(self):
        self.assertEqual(queries.summary(Filters()), queries.EMPTY_SUMMARY)

    def test_sales_over_time_has_no_buckets(self):
        self.assertEqual(queries.sales_over_time(Filters(), "month")["buckets"], [])

    def test_top_lists_are_empty(self):
        self.assertEqual(queries.top_products(Filters(), "revenue", 10, 0)["total"], 0)
        self.assertEqual(queries.top_brands(Filters(), "revenue", 10)["results"], [])

    def test_filter_options_are_empty_with_null_bounds(self):
        options = queries.filter_options()
        self.assertEqual(options["brands"], [])
        self.assertEqual(options["date_range"], {"min": None, "max": None})
