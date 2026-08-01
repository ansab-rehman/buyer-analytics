"""Query-parameter parsing and validation.

Filters are the part of this API most likely to go quietly wrong, so validation is explicit
and shared. Unknown dimension values are rejected rather than silently returning an empty
result set, because an empty chart that looks like real data is worse than an error.
"""

from django.conf import settings
from django.core.cache import cache
from rest_framework import serializers

from .queries import filter_options
from .sql import Filters

GRANULARITIES = ("day", "week", "month")
SORT_FIELDS = ("revenue", "units", "orders")
MAX_LIMIT = 100
DEFAULT_LIMIT = 10
OPTIONS_CACHE_KEY = "filter-options"


class FilterParamsSerializer(serializers.Serializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)
    brand_id = serializers.ListField(child=serializers.IntegerField(), required=False)
    category = serializers.ListField(child=serializers.CharField(), required=False)
    city = serializers.ListField(child=serializers.CharField(), required=False)

    def validate(self, attrs):
        start, end = attrs.get("start"), attrs.get("end")
        if start and end and start > end:
            raise serializers.ValidationError(
                {
                    "end": (
                        f"end ({end.isoformat()}) must not be before start "
                        f"({start.isoformat()}). The range is half-open [start, end)."
                    )
                }
            )
        return attrs


def cached_filter_options() -> dict:
    """Filter options, cached because they also back every dimension validation."""
    ttl = settings.CACHE_TTL_SECONDS
    if ttl <= 0:
        return filter_options()
    options = cache.get(OPTIONS_CACHE_KEY)
    if options is None:
        options = filter_options()
        cache.set(OPTIONS_CACHE_KEY, options, ttl)
    return options


def parse_filters(request) -> Filters:
    data = {
        key: values
        for key, values in (
            (name, _multi_values(request, name)) for name in ("brand_id", "category", "city")
        )
        if values
    }
    for name in ("start", "end"):
        if request.query_params.get(name) not in (None, ""):
            data[name] = request.query_params[name]

    serializer = FilterParamsSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    validated = serializer.validated_data

    # Sort so identical filter sets share one cache key regardless of query-string order.
    brand_ids = tuple(sorted(validated.get("brand_id", ())))
    categories = tuple(sorted(validated.get("category", ())))
    cities = tuple(sorted(validated.get("city", ())))
    _reject_unknown(brand_ids, categories, cities)

    return Filters(
        start=validated.get("start"),
        end=validated.get("end"),
        brand_ids=brand_ids,
        categories=categories,
        cities=cities,
    )


def _multi_values(request, name: str) -> list[str]:
    """Accept both ``?brand_id=1&brand_id=2`` and ``?brand_id=1,2``."""
    values: list[str] = []
    for raw in request.query_params.getlist(name):
        values.extend(part.strip() for part in raw.split(",") if part.strip())
    return values


def _reject_unknown(brand_ids, categories, cities) -> None:
    options = cached_filter_options()
    known = {
        "brand_id": {brand["id"] for brand in options["brands"]},
        "category": set(options["categories"]),
        "city": set(options["cities"]),
    }
    errors = {}
    for name, supplied in (
        ("brand_id", brand_ids),
        ("category", categories),
        ("city", cities),
    ):
        unknown = [value for value in supplied if value not in known[name]]
        if unknown:
            errors[name] = f"Unknown {name} value(s): {', '.join(str(v) for v in unknown)}"
    if errors:
        raise serializers.ValidationError(errors)


def parse_granularity(request) -> str:
    value = request.query_params.get("granularity", "month")
    if value not in GRANULARITIES:
        raise serializers.ValidationError(
            {"granularity": f"Must be one of: {', '.join(GRANULARITIES)}."}
        )
    return value


def parse_sort(request) -> str:
    value = request.query_params.get("sort", "revenue")
    if value not in SORT_FIELDS:
        raise serializers.ValidationError({"sort": f"Must be one of: {', '.join(SORT_FIELDS)}."})
    return value


def parse_pagination(request, default_limit: int = DEFAULT_LIMIT) -> tuple[int, int]:
    """Clamp rather than reject out-of-range paging; responses echo the effective values."""
    limit = _positive_int(request, "limit", default_limit)
    offset = _positive_int(request, "offset", 0)
    return min(max(limit, 1), MAX_LIMIT), max(offset, 0)


def _positive_int(request, name: str, default: int) -> int:
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise serializers.ValidationError({name: "Must be an integer."}) from None
