"""HTTP layer: validate parameters, serve from cache when possible, return JSON.

Views hold no aggregation logic — that is entirely in queries.py — and no view ever returns
raw rows for the client to reduce.
"""

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.views import exception_handler

from . import queries
from .db import DatasetUnavailable, dataset_cursor
from .params import (
    cached_filter_options,
    parse_filters,
    parse_granularity,
    parse_pagination,
    parse_sort,
)

API_VERSION = "1.0"


def analytics_exception_handler(exc, context):
    """Surface an unreadable dataset as 503 rather than an opaque 500."""
    if isinstance(exc, DatasetUnavailable):
        return Response(
            {"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
    return exception_handler(exc, context)


def _cached_response(key: str, producer):
    """Return a payload plus an X-Cache header so caching is observable in devtools."""
    ttl = settings.CACHE_TTL_SECONDS
    if ttl <= 0:
        return Response(producer(), headers={"X-Cache": "BYPASS"})
    payload = cache.get(key)
    if payload is not None:
        return Response(payload, headers={"X-Cache": "HIT"})
    payload = producer()
    cache.set(key, payload, ttl)
    return Response(payload, headers={"X-Cache": "MISS"})


@api_view(["GET"])
def api_root(request):
    endpoints = {
        name: reverse(name, request=request)
        for name in ("health", "filters", "summary", "sales-over-time", "top-products", "top-brands")
    }
    endpoints["product-insights"] = reverse(
        "product-insights", args=[1], request=request
    ).replace("/products/1/", "/products/{product_id}/")
    return Response(
        {
            "name": "LAAM buyer-behaviour analytics API",
            "version": API_VERSION,
            "date_range_semantics": "Half-open [start, end): start is inclusive, end is exclusive.",
            "shared_filters": ["start", "end", "brand_id", "category", "city"],
            "endpoints": endpoints,
        }
    )


@api_view(["GET"])
def health(request):
    """Actually query the dataset, so this check can fail when the data is unusable."""
    try:
        with dataset_cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception as exc:
        return Response(
            {"status": "unavailable", "dataset": str(settings.DATASET_PATH), "detail": str(exc)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"status": "ok", "dataset": str(settings.DATASET_PATH)})


@api_view(["GET"])
def filters(request):
    return _cached_response("filters", cached_filter_options)


@api_view(["GET"])
def summary(request):
    filter_set = parse_filters(request)
    return _cached_response(
        f"summary:{filter_set.cache_key()}", lambda: queries.summary(filter_set)
    )


@api_view(["GET"])
def sales_over_time(request):
    filter_set = parse_filters(request)
    granularity = parse_granularity(request)
    return _cached_response(
        f"sales:{filter_set.cache_key()}:{granularity}",
        lambda: queries.sales_over_time(filter_set, granularity),
    )


@api_view(["GET"])
def top_products(request):
    filter_set = parse_filters(request)
    sort = parse_sort(request)
    limit, offset = parse_pagination(request)
    return _cached_response(
        f"products:{filter_set.cache_key()}:{sort}:{limit}:{offset}",
        lambda: queries.top_products(filter_set, sort, limit, offset),
    )


@api_view(["GET"])
def top_brands(request):
    filter_set = parse_filters(request)
    sort = parse_sort(request)
    limit, _ = parse_pagination(request, default_limit=20)
    return _cached_response(
        f"brands:{filter_set.cache_key()}:{sort}:{limit}",
        lambda: queries.top_brands(filter_set, sort, limit),
    )


@api_view(["GET"])
def product_insights(request, product_id: int):
    """Market-basket view. Scoped by date range only — see queries.product_insights."""
    filter_set = parse_filters(request)
    limit, _ = parse_pagination(request, default_limit=8)
    if queries.get_product(product_id) is None:
        return Response(
            {"detail": f"No product with id {product_id}."}, status=status.HTTP_404_NOT_FOUND
        )
    return _cached_response(
        f"insights:{product_id}:{filter_set.start}:{filter_set.end}:{limit}",
        lambda: queries.product_insights(product_id, filter_set.start, filter_set.end, limit),
    )
