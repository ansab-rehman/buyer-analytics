"""SQL building blocks shared by every aggregate query.

There is one canonical join and one filter builder, so a fix to either applies to every
endpoint at once. All user-supplied values are bound as ``?`` parameters; no user input is
ever interpolated into SQL text.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

# The single fact join used by every aggregate. `customers` is joined unconditionally so
# that one join clause serves every endpoint: it is a primary-key lookup on 200 rows, and
# the uniformity is worth more than the microseconds.
FACT_JOIN = """
    FROM order_items oi
    JOIN orders    o ON o.id = oi.order_id
    JOIN products  p ON p.id = oi.product_id
    JOIN brands    b ON b.id = p.brand_id
    JOIN customers c ON c.id = o.customer_id
"""

REVENUE = "SUM(oi.quantity * oi.unit_price)"

# Bucket expressions all resolve to the ISO date on which the bucket starts, so the API
# returns one uniform period format regardless of granularity.
PERIOD_EXPR = {
    "day": "date(o.created_at)",
    "week": "date(o.created_at, 'weekday 0', '-6 days')",  # Monday of that week
    "month": "date(o.created_at, 'start of month')",
}

SORT_EXPR = {
    "revenue": REVENUE,
    "units": "SUM(oi.quantity)",
    "orders": "COUNT(DISTINCT o.id)",
}


@dataclass(frozen=True)
class Filters:
    """Normalized, already-validated filter set.

    ``start`` is inclusive and ``end`` is exclusive — a half-open ``[start, end)`` range.
    Both are plain dates; because ``orders.created_at`` is TEXT in ``YYYY-MM-DD HH:MM:SS``
    form, comparing it against a date-only string is lexicographically correct, so
    ``created_at < '2026-06-30'`` excludes all of 30 June.
    """

    start: date | None = None
    end: date | None = None
    brand_ids: tuple[int, ...] = field(default_factory=tuple)
    categories: tuple[str, ...] = field(default_factory=tuple)
    cities: tuple[str, ...] = field(default_factory=tuple)

    def is_empty_range(self) -> bool:
        """True when the range provably selects nothing, e.g. start == end."""
        return self.start is not None and self.end is not None and self.start >= self.end

    def cache_key(self) -> str:
        """A readable cache key fragment, e.g. ``2025-07-01:2026-01-01:b=1,2:c=Kurta``."""
        parts = [
            self.start.isoformat() if self.start else "*",
            self.end.isoformat() if self.end else "*",
        ]
        if self.brand_ids:
            parts.append("b=" + ",".join(str(i) for i in self.brand_ids))
        if self.categories:
            parts.append("c=" + ",".join(self.categories))
        if self.cities:
            parts.append("t=" + ",".join(self.cities))
        return ":".join(parts)


def build_filters(filters: Filters, *, orders_alias: str = "o") -> tuple[str, list]:
    """Return a ``WHERE ...`` clause (or empty string) and its bound parameters."""
    clauses: list[str] = []
    params: list = []

    if filters.start is not None:
        clauses.append(f"{orders_alias}.created_at >= ?")
        params.append(filters.start.isoformat())
    if filters.end is not None:
        clauses.append(f"{orders_alias}.created_at < ?")
        params.append(filters.end.isoformat())
    if filters.brand_ids:
        clauses.append(f"p.brand_id IN ({_placeholders(filters.brand_ids)})")
        params.extend(filters.brand_ids)
    if filters.categories:
        clauses.append(f"p.category IN ({_placeholders(filters.categories)})")
        params.extend(filters.categories)
    if filters.cities:
        clauses.append(f"c.city IN ({_placeholders(filters.cities)})")
        params.extend(filters.cities)

    if not clauses:
        return "", params
    return "WHERE " + " AND ".join(clauses), params


def build_date_filter(start: date | None, end: date | None, alias: str = "o") -> tuple[str, list]:
    """Date-range-only variant, for queries that must ignore dimension filters."""
    return build_filters(Filters(start=start, end=end), orders_alias=alias)


def _placeholders(values) -> str:
    return ",".join("?" for _ in values)


def truncate_period(day: date, granularity: str) -> date:
    """Python mirror of PERIOD_EXPR, used to generate zero-filled buckets."""
    if granularity == "day":
        return day
    if granularity == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def next_period(day: date, granularity: str) -> date:
    if granularity == "day":
        return day + timedelta(days=1)
    if granularity == "week":
        return day + timedelta(days=7)
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


def period_starts(start: date, end: date, granularity: str) -> list[date]:
    """Every bucket start in the half-open range ``[start, end)``.

    The first bucket is the truncated ``start``, which may precede ``start`` itself — a
    part-month still belongs in its month bucket.
    """
    if start >= end:
        return []
    out = []
    current = truncate_period(start, granularity)
    while current < end:
        out.append(current)
        current = next_period(current, granularity)
    return out
