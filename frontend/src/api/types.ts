export type Granularity = 'day' | 'week' | 'month';
export type SortField = 'revenue' | 'units' | 'orders';

export interface Brand {
  id: number;
  name: string;
}

export interface FilterOptions {
  brands: Brand[];
  categories: string[];
  cities: string[];
  date_range: { min: string | null; max: string | null };
}

export interface Summary {
  revenue: number;
  orders: number;
  units: number;
  customers: number;
  avg_order_value: number;
}

export interface SalesBucket {
  period: string;
  revenue: number;
  orders: number;
  units: number;
}

export interface SalesOverTime {
  granularity: Granularity;
  buckets: SalesBucket[];
}

export interface ProductRow {
  id: number;
  name: string;
  category: string;
  brand_id: number;
  brand: string;
  revenue: number;
  units: number;
  orders: number;
}

export interface TopProducts {
  results: ProductRow[];
  total: number;
  limit: number;
  offset: number;
}

export interface BrandRow {
  id: number;
  name: string;
  revenue: number;
  units: number;
  orders: number;
  products: number;
  share_of_revenue: number;
}

export interface TopBrands {
  results: BrandRow[];
  total_revenue: number;
}

export interface CoPurchase {
  id: number;
  name: string;
  category: string;
  brand_id: number;
  brand: string;
  co_orders: number;
  partner_orders: number;
  confidence: number;
  lift: number;
}

export interface ProductInsights {
  product: {
    id: number;
    name: string;
    category: string;
    price: number;
    brand_id: number;
    brand: string;
  };
  orders_containing: number;
  customers_who_bought: number;
  share_of_customers: number;
  frequently_bought_together: CoPurchase[];
}
