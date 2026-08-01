from django.urls import path

from . import views

urlpatterns = [
    path("", views.api_root, name="api-root"),
    path("health/", views.health, name="health"),
    path("filters/", views.filters, name="filters"),
    path("summary/", views.summary, name="summary"),
    path("sales-over-time/", views.sales_over_time, name="sales-over-time"),
    path("top-products/", views.top_products, name="top-products"),
    path("top-brands/", views.top_brands, name="top-brands"),
    path(
        "products/<int:product_id>/insights/",
        views.product_insights,
        name="product-insights",
    ),
]
