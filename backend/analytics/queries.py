"""Aggregate queries against the analytics dataset.

Every aggregate is computed by SQLite. The only post-processing done in Python is
zero-filling empty time buckets and deriving ratios (average order value, revenue share,
confidence, lift) from values SQL already returned — those need a second aggregate as the
denominator, so doing them here avoids a redundant pass over the data.

Monetary values are rounded once, here, on the way out. Rounding inside SQL and again at the
edge would compound the error.
"""

from datetime import date, datetime, timedelta

from .db import fetch_all, fetch_one
from .sql import (
    FACT_JOIN,
    PERIOD_EXPR,
    REVENUE,
    SORT_EXPR,
    Filters,
    build_date_filter,
    build_filters,
    period_starts,
)

EMPTY_SUMMARY = {
    "revenue": 0.0,
    "orders": 0,
    "units": 0,
    "customers": 0,
    "avg_order_value": 0.0,
}


def _money(value) -> float:
    return round(float(value or 0), 2)


def _ratio(numerator, denominator) -> float:
    if not denominator:
        return 0.0
    return round(numerator / denominator, 4)


def dataset_date_bounds() -> tuple[date, date] | None:
    """Earliest and latest order dates, or None when there are no orders."""
    row = fetch_one("SELECT date(MIN(created_at)) AS lo, date(MAX(created_at)) AS hi FROM orders")
    if not row or not row["lo"]:
        return None
    parse = lambda value: datetime.strptime(value, "%Y-%m-%d").date()  # noqa: E731
    return parse(row["lo"]), parse(row["hi"])


def filter_options() -> dict:
    bounds = dataset_date_bounds()
    return {
        "brands": fetch_all("SELECT id, name FROM brands ORDER BY name"),
        "categories": [
            row["category"]
            for row in fetch_all("SELECT DISTINCT category FROM products ORDER BY category")
        ],
        "cities": [
            row["city"] for row in fetch_all("SELECT DISTINCT city FROM customers ORDER BY city")
        ],
        "date_range": {
            "min": bounds[0].isoformat() if bounds else None,
            "max": bounds[1].isoformat() if bounds else None,
        },
    }


def summary(filters: Filters) -> dict:
    if filters.is_empty_range():
        return dict(EMPTY_SUMMARY)

    where, params = build_filters(filters)
    row = fetch_one(
        f"""
        SELECT COALESCE({REVENUE}, 0)        AS revenue,
               COUNT(DISTINCT o.id)          AS orders,
               COALESCE(SUM(oi.quantity), 0) AS units,
               COUNT(DISTINCT o.customer_id) AS customers
        {FACT_JOIN}
        {where}
        """,
        params,
    )
    revenue, orders = _money(row["revenue"]), row["orders"]
    return {
        "revenue": revenue,
        "orders": orders,
        "units": row["units"],
        "customers": row["customers"],
        "avg_order_value": _money(revenue / orders) if orders else 0.0,
    }


def sales_over_time(filters: Filters, granularity: str) -> dict:
    """Revenue, orders and units per period, with empty periods present as zeroes.

    A period with no sales must appear as 0 rather than be missing, otherwise the chart
    silently closes the gap and implies continuous trade.
    """
    buckets = _expected_buckets(filters, granularity)
    if not buckets:
        return {"granularity": granularity, "buckets": []}

    where, params = build_filters(filters)
    period = PERIOD_EXPR[granularity]
    rows = fetch_all(
        f"""
        SELECT {period}                      AS period,
               {REVENUE}                     AS revenue,
               COUNT(DISTINCT o.id)          AS orders,
               SUM(oi.quantity)              AS units
        {FACT_JOIN}
        {where}
        GROUP BY period
        ORDER BY period
        """,
        params,
    )
    by_period = {row["period"]: row for row in rows}

    return {
        "granularity": granularity,
        "buckets": [
            {
                "period": key,
                "revenue": _money(by_period[key]["revenue"]) if key in by_period else 0.0,
                "orders": by_period[key]["orders"] if key in by_period else 0,
                "units": by_period[key]["units"] if key in by_period else 0,
            }
            for key in (bucket.isoformat() for bucket in buckets)
        ],
    }


def _expected_buckets(filters: Filters, granularity: str) -> list[date]:
    """Bucket starts to render, falling back to the dataset's own span when unbounded."""
    if filters.is_empty_range():
        return []
    start, end = filters.start, filters.end
    if start is None or end is None:
        bounds = dataset_date_bounds()
        if bounds is None:
            return []
        start = bounds[0] if start is None else start
        # The dataset's last day is inclusive, but the range end is exclusive.
        end = bounds[1] + timedelta(days=1) if end is None else end
    return period_starts(start, end, granularity)


def top_products(filters: Filters, sort: str, limit: int, offset: int) -> dict:
    if filters.is_empty_range():
        return {"results": [], "total": 0, "limit": limit, "offset": offset}

    where, params = build_filters(filters)
    total = fetch_one(
        f"SELECT COUNT(*) AS total FROM (SELECT p.id {FACT_JOIN} {where} GROUP BY p.id)",
        params,
    )["total"]

    # Tie-break on p.id so pagination is stable: without it, products with equal revenue
    # can shuffle between pages and rows get repeated or skipped.
    rows = fetch_all(
        f"""
        SELECT p.id, p.name, p.category, p.brand_id,
               b.name                        AS brand,
               {REVENUE}                     AS revenue,
               SUM(oi.quantity)              AS units,
               COUNT(DISTINCT o.id)          AS orders
        {FACT_JOIN}
        {where}
        GROUP BY p.id
        ORDER BY {SORT_EXPR[sort]} DESC, p.id
        LIMIT ? OFFSET ?
        """,
        params + [limit, offset],
    )
    for row in rows:
        row["revenue"] = _money(row["revenue"])
    return {"results": rows, "total": total, "limit": limit, "offset": offset}


def top_brands(filters: Filters, sort: str, limit: int) -> dict:
    if filters.is_empty_range():
        return {"results": [], "total_revenue": 0.0}

    where, params = build_filters(filters)
    rows = fetch_all(
        f"""
        SELECT b.id, b.name,
               {REVENUE}                     AS revenue,
               SUM(oi.quantity)              AS units,
               COUNT(DISTINCT o.id)          AS orders,
               COUNT(DISTINCT p.id)          AS products
        {FACT_JOIN}
        {where}
        GROUP BY b.id
        ORDER BY {SORT_EXPR[sort]} DESC, b.id
        LIMIT ?
        """,
        params + [limit],
    )
    # Share is of all filtered revenue, not just the revenue of the brands returned, so a
    # limited result set still reports honest percentages.
    total_revenue = _money(
        fetch_one(f"SELECT COALESCE({REVENUE}, 0) AS revenue {FACT_JOIN} {where}", params)["revenue"]
    )
    for row in rows:
        row["revenue"] = _money(row["revenue"])
        row["share_of_revenue"] = _ratio(row["revenue"], total_revenue)
    return {"results": rows, "total_revenue": total_revenue}


def get_product(product_id: int) -> dict | None:
    return fetch_one(
        """
        SELECT p.id, p.name, p.category, p.price, p.brand_id, b.name AS brand
        FROM products p
        JOIN brands b ON b.id = p.brand_id
        WHERE p.id = ?
        """,
        [product_id],
    )


def product_insights(product_id: int, start: date | None, end: date | None, limit: int) -> dict:
    """Market-basket view of one product.

    Deliberately scoped by date range only: applying the brand/category/city filters to the
    partner products would hide exactly the cross-brand affinity that makes this useful.

    ``co_orders`` is the number of orders containing both products, which reproduces
    reference query 4. Confidence and lift are added because raw co-occurrence over-ranks
    bestsellers, which co-occur with everything.
    """
    product = get_product(product_id)
    if product is None:
        return None

    empty_range = start is not None and end is not None and start >= end
    if empty_range:
        return {
            "product": product,
            "orders_containing": 0,
            "customers_who_bought": 0,
            "share_of_customers": 0.0,
            "frequently_bought_together": [],
        }

    date_where, date_params = build_date_filter(start, end)
    anchor = fetch_one(
        f"""
        SELECT COUNT(DISTINCT o.id)          AS orders,
               COUNT(DISTINCT o.customer_id) AS customers
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        {_and(date_where, "oi.product_id = ?")}
        """,
        date_params + [product_id],
    )
    scope = fetch_one(
        f"""
        SELECT COUNT(*)                      AS orders,
               COUNT(DISTINCT o.customer_id) AS customers
        FROM orders o
        {date_where}
        """,
        date_params,
    )

    partners = _co_occurring_products(product_id, date_where, date_params)
    for row in partners:
        # confidence: of the orders containing this product, what share also contained the
        # partner. lift: how much more likely that is than the partner's baseline rate.
        confidence = row["co_orders"] / anchor["orders"] if anchor["orders"] else 0.0
        baseline = row["partner_orders"] / scope["orders"] if scope["orders"] else 0.0
        row["confidence"] = round(confidence, 4)
        row["lift"] = round(confidence / baseline, 4) if baseline else 0.0
    # Ranked by co-occurrence to match reference query 4, with lift breaking ties. The
    # candidate set is bounded by the product count, so it is sorted and sliced here rather
    # than in SQL, which keeps lift available as a tie-break.
    partners.sort(key=lambda row: (-row["co_orders"], -row["lift"], row["id"]))

    return {
        "product": product,
        "orders_containing": anchor["orders"],
        "customers_who_bought": anchor["customers"],
        "share_of_customers": _ratio(anchor["customers"], scope["customers"]),
        "frequently_bought_together": partners[:limit],
    }


def _co_occurring_products(product_id: int, date_where: str, date_params: list) -> list[dict]:
    return fetch_all(
        f"""
        WITH scoped_orders AS (
            SELECT o.id FROM orders o {date_where}
        ),
        anchor_orders AS (
            SELECT DISTINCT oi.order_id
            FROM order_items oi
            JOIN scoped_orders s ON s.id = oi.order_id
            WHERE oi.product_id = ?
        ),
        product_orders AS (
            SELECT oi.product_id, COUNT(DISTINCT oi.order_id) AS partner_orders
            FROM order_items oi
            JOIN scoped_orders s ON s.id = oi.order_id
            GROUP BY oi.product_id
        )
        SELECT p.id, p.name, p.category, p.brand_id,
               b.name                             AS brand,
               COUNT(DISTINCT oi.order_id)        AS co_orders,
               po.partner_orders                  AS partner_orders
        FROM anchor_orders a
        JOIN order_items oi   ON oi.order_id = a.order_id AND oi.product_id <> ?
        JOIN products p       ON p.id = oi.product_id
        JOIN brands b         ON b.id = p.brand_id
        JOIN product_orders po ON po.product_id = p.id
        GROUP BY p.id
        ORDER BY co_orders DESC, p.id
        """,
        date_params + [product_id, product_id],
    )


def _and(where: str, extra: str) -> str:
    """Append a condition to a possibly-empty WHERE clause."""
    return f"{where} AND {extra}" if where else f"WHERE {extra}"
