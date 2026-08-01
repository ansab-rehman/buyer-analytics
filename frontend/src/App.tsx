import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { api } from './api/client';
import type { FilterSelection } from './api/client';
import { FilterBar } from './components/FilterBar';
import { KpiCards } from './components/KpiCards';
import { Message } from './components/Panel';
import { ProductInsightsPanel } from './components/ProductInsightsPanel';
import { SalesOverTimeChart } from './components/SalesOverTimeChart';
import { TopBrandsChart } from './components/TopBrandsChart';
import { TopProductsTable } from './components/TopProductsTable';
import { useDashboardState } from './hooks/useDashboardState';

const PAGE_SIZE = 10;

export default function App() {
  const { state, actions, activeFilterCount } = useDashboardState();
  const [page, setPage] = useState(0);
  const selectedProductId = state.productId;

  // Filters changing invalidates the current page position.
  const selection: FilterSelection = {
    start: state.start,
    end: state.end,
    brandIds: state.brandIds,
    categories: state.categories,
    cities: state.cities,
  };
  const selectionKey = JSON.stringify(selection);
  useEffect(() => {
    setPage(0);
  }, [selectionKey, state.sort]);

  const options = useQuery({
    queryKey: ['filters'],
    queryFn: ({ signal }) => api.filterOptions(signal),
    staleTime: Infinity,
  });

  const summary = useQuery({
    queryKey: ['summary', selectionKey],
    queryFn: ({ signal }) => api.summary(selection, signal),
  });

  const sales = useQuery({
    queryKey: ['sales', selectionKey, state.granularity],
    queryFn: ({ signal }) => api.salesOverTime(selection, state.granularity, signal),
  });

  const brands = useQuery({
    queryKey: ['brands', selectionKey, state.sort],
    queryFn: ({ signal }) => api.topBrands(selection, state.sort, signal),
  });

  const products = useQuery({
    queryKey: ['products', selectionKey, state.sort, page],
    queryFn: ({ signal }) =>
      api.topProducts(selection, state.sort, PAGE_SIZE, page * PAGE_SIZE, signal),
  });

  const insights = useQuery({
    queryKey: ['insights', selectedProductId, state.start, state.end],
    queryFn: ({ signal }) => api.productInsights(selectedProductId as number, selection, signal),
    enabled: selectedProductId !== null,
  });

  return (
    <div className="app">
      <header className="app-head">
        <div>
          <p className="app-brand">LAAM DASHBOARD</p>
          <h1>Buyer behaviour analytics</h1>
          <p className="muted">
            What customers actually buy, by product, by brand, and over time. Every figure is
            aggregated in the database, not in this browser.
          </p>
        </div>
      </header>

      {options.isError ? (
        <Message
          tone="error"
          title="Cannot reach the analytics API"
          detail={
            options.error instanceof Error
              ? options.error.message
              : 'Check that the backend is running.'
          }
        />
      ) : null}

      <FilterBar
        options={options.data}
        state={state}
        actions={actions}
        activeFilterCount={activeFilterCount}
      />

      <KpiCards summary={summary.data} isLoading={summary.isPending} error={summary.error} />

      <SalesOverTimeChart
        data={sales.data}
        isLoading={sales.isPending}
        error={sales.error}
        granularity={state.granularity}
        onGranularityChange={actions.setGranularity}
      />

      <div className="two-column">
        <TopBrandsChart
          data={brands.data}
          isLoading={brands.isPending}
          error={brands.error}
          selectedBrandIds={state.brandIds}
          onSelectBrand={actions.focusBrand}
        />
        <TopProductsTable
          data={products.data}
          isLoading={products.isPending}
          error={products.error}
          sort={state.sort}
          onSortChange={actions.setSort}
          page={page}
          pageSize={PAGE_SIZE}
          onPageChange={setPage}
          selectedProductId={selectedProductId}
          onSelectProduct={actions.selectProduct}
        />
      </div>

      {selectedProductId !== null ? (
        <>
          <div className="scrim" onClick={() => actions.selectProduct(null)} />
          <ProductInsightsPanel
            productId={selectedProductId}
            data={insights.data}
            isLoading={insights.isPending}
            error={insights.error}
            onClose={() => actions.selectProduct(null)}
          />
        </>
      ) : null}
    </div>
  );
}
