"""Unit tests for the SQL building blocks — no database involved."""

from datetime import date

from django.test import SimpleTestCase

from analytics.sql import Filters, build_filters, period_starts, truncate_period


class PeriodBucketTests(SimpleTestCase):
    """period_starts drives zero-filling, so its boundaries matter more than most things."""

    def test_daily_buckets_are_inclusive_of_start_and_exclusive_of_end(self):
        buckets = period_starts(date(2025, 1, 1), date(2025, 1, 4), "day")
        self.assertEqual(buckets, [date(2025, 1, 1), date(2025, 1, 2), date(2025, 1, 3)])

    def test_empty_range_produces_no_buckets(self):
        self.assertEqual(period_starts(date(2025, 1, 1), date(2025, 1, 1), "day"), [])

    def test_inverted_range_produces_no_buckets(self):
        self.assertEqual(period_starts(date(2025, 2, 1), date(2025, 1, 1), "day"), [])

    def test_first_month_bucket_precedes_a_mid_month_start(self):
        # Sales from 15 Jan still belong in the January bucket.
        buckets = period_starts(date(2025, 1, 15), date(2025, 3, 1), "month")
        self.assertEqual(buckets, [date(2025, 1, 1), date(2025, 2, 1)])

    def test_month_buckets_roll_over_a_year(self):
        buckets = period_starts(date(2025, 11, 1), date(2026, 2, 1), "month")
        self.assertEqual(buckets, [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1)])

    def test_week_buckets_start_on_monday(self):
        # 2025-01-10 is a Friday; its week starts Monday 2025-01-06.
        buckets = period_starts(date(2025, 1, 10), date(2025, 1, 20), "week")
        self.assertEqual(buckets, [date(2025, 1, 6), date(2025, 1, 13)])

    def test_truncate_week_is_idempotent_on_a_monday(self):
        monday = date(2025, 1, 6)
        self.assertEqual(truncate_period(monday, "week"), monday)

    def test_truncate_week_of_a_sunday_looks_back(self):
        self.assertEqual(truncate_period(date(2025, 1, 12), "week"), date(2025, 1, 6))

    def test_leap_day_is_a_normal_daily_bucket(self):
        buckets = period_starts(date(2024, 2, 28), date(2024, 3, 1), "day")
        self.assertEqual(buckets, [date(2024, 2, 28), date(2024, 2, 29)])


class BuildFiltersTests(SimpleTestCase):
    def test_no_filters_yields_no_where_clause(self):
        where, params = build_filters(Filters())
        self.assertEqual(where, "")
        self.assertEqual(params, [])

    def test_dates_use_half_open_comparisons(self):
        where, params = build_filters(Filters(start=date(2025, 1, 1), end=date(2025, 2, 1)))
        self.assertIn("o.created_at >= ?", where)
        self.assertIn("o.created_at < ?", where)
        self.assertEqual(params, ["2025-01-01", "2025-02-01"])

    def test_every_value_is_bound_as_a_parameter(self):
        where, params = build_filters(
            Filters(brand_ids=(1, 2), categories=("Kurta",), cities=("Lahore", "Multan"))
        )
        self.assertIn("p.brand_id IN (?,?)", where)
        self.assertIn("p.category IN (?)", where)
        self.assertIn("c.city IN (?,?)", where)
        self.assertEqual(params, [1, 2, "Kurta", "Lahore", "Multan"])

    def test_a_quote_in_a_value_stays_a_parameter(self):
        where, params = build_filters(Filters(cities=("'; DROP TABLE orders; --",)))
        self.assertEqual(where, "WHERE c.city IN (?)")
        self.assertEqual(params, ["'; DROP TABLE orders; --"])


class EmptyRangeTests(SimpleTestCase):
    def test_equal_bounds_are_an_empty_range(self):
        self.assertTrue(Filters(start=date(2025, 1, 1), end=date(2025, 1, 1)).is_empty_range())

    def test_normal_range_is_not_empty(self):
        self.assertFalse(Filters(start=date(2025, 1, 1), end=date(2025, 1, 2)).is_empty_range())

    def test_unbounded_range_is_not_empty(self):
        self.assertFalse(Filters().is_empty_range())


class CacheKeyTests(SimpleTestCase):
    def test_key_is_readable_and_uses_stars_for_open_bounds(self):
        self.assertEqual(Filters().cache_key(), "*:*")

    def test_key_includes_every_dimension(self):
        key = Filters(
            start=date(2025, 1, 1),
            end=date(2025, 2, 1),
            brand_ids=(1, 2),
            categories=("Kurta",),
            cities=("Lahore",),
        ).cache_key()
        self.assertEqual(key, "2025-01-01:2025-02-01:b=1,2:c=Kurta:t=Lahore")

    def test_different_filters_do_not_collide(self):
        self.assertNotEqual(
            Filters(brand_ids=(1,)).cache_key(), Filters(categories=("1",)).cache_key()
        )
