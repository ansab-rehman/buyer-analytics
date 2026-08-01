import { useCallback, useEffect, useMemo, useState } from 'react';

import type { FilterSelection } from '../api/client';
import type { Granularity, SortField } from '../api/types';

export interface DashboardState extends FilterSelection {
  granularity: Granularity;
  sort: SortField;
  /** Product whose co-purchase drawer is open, kept in the URL so it can be shared. */
  productId: number | null;
}

const DEFAULT_STATE: DashboardState = {
  start: null,
  end: null,
  brandIds: [],
  categories: [],
  cities: [],
  granularity: 'month',
  sort: 'revenue',
  productId: null,
};

const GRANULARITIES: Granularity[] = ['day', 'week', 'month'];
const SORTS: SortField[] = ['revenue', 'units', 'orders'];

function readFromUrl(): DashboardState {
  const params = new URLSearchParams(window.location.search);
  const granularity = params.get('granularity') as Granularity | null;
  const sort = params.get('sort') as SortField | null;
  const productId = Number(params.get('product'));
  return {
    productId: Number.isInteger(productId) && productId > 0 ? productId : null,
    start: params.get('start'),
    end: params.get('end'),
    brandIds: params
      .getAll('brand')
      .map(Number)
      .filter((value) => Number.isInteger(value) && value > 0),
    categories: params.getAll('category'),
    cities: params.getAll('city'),
    granularity: granularity && GRANULARITIES.includes(granularity) ? granularity : 'month',
    sort: sort && SORTS.includes(sort) ? sort : 'revenue',
  };
}

function writeToUrl(state: DashboardState): void {
  const params = new URLSearchParams();
  if (state.start) params.set('start', state.start);
  if (state.end) params.set('end', state.end);
  state.brandIds.forEach((id) => params.append('brand', String(id)));
  state.categories.forEach((value) => params.append('category', value));
  state.cities.forEach((value) => params.append('city', value));
  if (state.granularity !== 'month') params.set('granularity', state.granularity);
  if (state.sort !== 'revenue') params.set('sort', state.sort);
  if (state.productId !== null) params.set('product', String(state.productId));
  const query = params.toString();
  window.history.replaceState(null, '', query ? `?${query}` : window.location.pathname);
}

function toggleValue<T>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

/**
 * Dashboard filter state, mirrored into the query string so a filtered view can be shared
 * and reloaded. The URL is the single source of truth on first render.
 */
export function useDashboardState() {
  const [state, setState] = useState<DashboardState>(readFromUrl);

  useEffect(() => {
    writeToUrl(state);
  }, [state]);

  const update = useCallback((patch: Partial<DashboardState>) => {
    setState((current) => ({ ...current, ...patch }));
  }, []);

  const actions = useMemo(
    () => ({
      setRange: (start: string | null, end: string | null) => update({ start, end }),
      setGranularity: (granularity: Granularity) => update({ granularity }),
      setSort: (sort: SortField) => update({ sort }),
      selectProduct: (productId: number | null) => update({ productId }),
      toggleBrand: (id: number) =>
        setState((current) => ({ ...current, brandIds: toggleValue(current.brandIds, id) })),
      toggleCategory: (value: string) =>
        setState((current) => ({ ...current, categories: toggleValue(current.categories, value) })),
      toggleCity: (value: string) =>
        setState((current) => ({ ...current, cities: toggleValue(current.cities, value) })),
      /** Drill-down: focus exactly one brand, replacing any existing brand selection. */
      focusBrand: (id: number) =>
        setState((current) => ({
          ...current,
          brandIds: current.brandIds.length === 1 && current.brandIds[0] === id ? [] : [id],
        })),
      clearFilters: () =>
        setState((current) => ({
          ...DEFAULT_STATE,
          granularity: current.granularity,
          sort: current.sort,
          productId: current.productId,
        })),
    }),
    [update],
  );

  const activeFilterCount =
    state.brandIds.length +
    state.categories.length +
    state.cities.length +
    (state.start || state.end ? 1 : 0);

  return { state, actions, activeFilterCount };
}

export type DashboardActions = ReturnType<typeof useDashboardState>['actions'];
