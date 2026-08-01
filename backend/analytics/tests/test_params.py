"""Parameter validation tests.

Filters silently doing the wrong thing is the failure mode that matters most here, so these
lean on rejecting bad input rather than only accepting good input.
"""

from datetime import date

from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from analytics.params import (
    MAX_LIMIT,
    parse_filters,
    parse_granularity,
    parse_pagination,
    parse_sort,
)

from .test_queries import FixtureDataTestCase


def make_request(query: str = "") -> Request:
    return Request(APIRequestFactory().get(f"/api/summary/?{query}"))


class FilterParsingTests(FixtureDataTestCase):
    def test_no_params_gives_an_unbounded_filter_set(self):
        filters = parse_filters(make_request())
        self.assertIsNone(filters.start)
        self.assertIsNone(filters.end)
        self.assertEqual(filters.brand_ids, ())

    def test_dates_are_parsed(self):
        filters = parse_filters(make_request("start=2025-01-01&end=2025-02-01"))
        self.assertEqual((filters.start, filters.end), (date(2025, 1, 1), date(2025, 2, 1)))

    def test_repeated_params_accumulate(self):
        filters = parse_filters(make_request("brand_id=1&brand_id=2"))
        self.assertEqual(filters.brand_ids, (1, 2))

    def test_comma_separated_params_are_also_accepted(self):
        filters = parse_filters(make_request("brand_id=1,2"))
        self.assertEqual(filters.brand_ids, (1, 2))

    def test_filter_order_is_normalized_for_cache_keys(self):
        # Query-string order must not produce distinct cache entries for the same set.
        a = parse_filters(make_request("brand_id=2&brand_id=1&city=Karachi&city=Lahore"))
        b = parse_filters(make_request("brand_id=1,2&city=Lahore,Karachi"))
        self.assertEqual(a.brand_ids, (1, 2))
        self.assertEqual(a.cities, ("Karachi", "Lahore"))
        self.assertEqual(a.cache_key(), b.cache_key())

    def test_blank_values_are_ignored_rather_than_rejected(self):
        # An untouched date input submitting "" should mean "no filter", not a 400.
        filters = parse_filters(make_request("start=&end=&brand_id="))
        self.assertIsNone(filters.start)
        self.assertEqual(filters.brand_ids, ())

    def test_equal_dates_are_allowed_as_an_empty_range(self):
        filters = parse_filters(make_request("start=2025-01-10&end=2025-01-10"))
        self.assertTrue(filters.is_empty_range())

    def test_inverted_range_is_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_filters(make_request("start=2025-02-01&end=2025-01-01"))
        self.assertIn("end", ctx.exception.detail)

    def test_malformed_date_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_filters(make_request("start=10-01-2025"))

    def test_impossible_date_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_filters(make_request("start=2025-02-30"))

    def test_non_integer_brand_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_filters(make_request("brand_id=alpha"))

    def test_unknown_brand_id_is_rejected_by_name(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_filters(make_request("brand_id=999"))
        self.assertIn("999", str(ctx.exception.detail["brand_id"]))

    def test_unknown_category_is_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_filters(make_request("category=Hoodie"))
        self.assertIn("Hoodie", str(ctx.exception.detail["category"]))

    def test_unknown_city_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_filters(make_request("city=Atlantis"))

    def test_known_values_from_the_fixture_are_accepted(self):
        filters = parse_filters(make_request("brand_id=1&category=Kurta&city=Lahore"))
        self.assertEqual(filters.brand_ids, (1,))
        self.assertEqual(filters.categories, ("Kurta",))
        self.assertEqual(filters.cities, ("Lahore",))

    def test_all_unknown_dimensions_are_reported_together(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_filters(make_request("brand_id=99&category=Hoodie&city=Atlantis"))
        self.assertEqual(set(ctx.exception.detail), {"brand_id", "category", "city"})


class GranularityAndSortTests(FixtureDataTestCase):
    def test_granularity_defaults_to_month(self):
        self.assertEqual(parse_granularity(make_request()), "month")

    def test_valid_granularities_are_accepted(self):
        for value in ("day", "week", "month"):
            self.assertEqual(parse_granularity(make_request(f"granularity={value}")), value)

    def test_unknown_granularity_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_granularity(make_request("granularity=fortnight"))

    def test_sort_defaults_to_revenue(self):
        self.assertEqual(parse_sort(make_request()), "revenue")

    def test_unknown_sort_is_rejected(self):
        # Rejected rather than ignored, because silently sorting by something else would be
        # indistinguishable from the API being wrong.
        with self.assertRaises(ValidationError):
            parse_sort(make_request("sort=price"))


class PaginationTests(FixtureDataTestCase):
    def test_defaults(self):
        self.assertEqual(parse_pagination(make_request()), (10, 0))

    def test_explicit_values(self):
        self.assertEqual(parse_pagination(make_request("limit=5&offset=10")), (5, 10))

    def test_limit_is_clamped_to_the_maximum(self):
        limit, _ = parse_pagination(make_request("limit=9999"))
        self.assertEqual(limit, MAX_LIMIT)

    def test_limit_is_clamped_to_at_least_one(self):
        self.assertEqual(parse_pagination(make_request("limit=0"))[0], 1)
        self.assertEqual(parse_pagination(make_request("limit=-3"))[0], 1)

    def test_negative_offset_is_clamped_to_zero(self):
        self.assertEqual(parse_pagination(make_request("offset=-5"))[1], 0)

    def test_non_integer_limit_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_pagination(make_request("limit=ten"))
