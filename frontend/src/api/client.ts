import type {
  FilterOptions,
  Granularity,
  ProductInsights,
  SalesOverTime,
  SortField,
  Summary,
  TopBrands,
  TopProducts,
} from './types';

const BASE = '/api';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/** Flatten DRF's ``{field: [message]}`` error bodies into one readable sentence. */
function describeError(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const entries = Object.entries(body as Record<string, unknown>);
    const detail = entries.find(([key]) => key === 'detail');
    if (detail) return String(detail[1]);
    const messages = entries.map(([field, value]) => {
      const text = Array.isArray(value) ? value.join(' ') : String(value);
      return `${field}: ${text}`;
    });
    if (messages.length) return messages.join('; ');
  }
  return `Request failed with status ${status}`;
}

async function get<T>(path: string, params?: URLSearchParams, signal?: AbortSignal): Promise<T> {
  const query = params && [...params.keys()].length ? `?${params}` : '';
  const response = await fetch(`${BASE}${path}${query}`, { signal });
  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      // Non-JSON error body; fall back to the status message.
    }
    throw new ApiError(describeError(body, response.status), response.status);
  }
  return (await response.json()) as T;
}

/** Filter values as the user sees them: ``end`` is the last day they want included. */
export interface FilterSelection {
  start: string | null;
  end: string | null;
  brandIds: number[];
  categories: string[];
  cities: string[];
}

export const EMPTY_SELECTION: FilterSelection = {
  start: null,
  end: null,
  brandIds: [],
  categories: [],
  cities: [],
};

export function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/**
 * Translate the UI's inclusive end date into the API's exclusive one.
 *
 * The API contract is half-open [start, end) to match the reference queries, but a person
 * picking "30 June" means June included, so the conversion belongs here rather than leaking
 * an off-by-one into every screen.
 */
export function toQuery(selection: FilterSelection): URLSearchParams {
  const params = new URLSearchParams();
  if (selection.start) params.set('start', selection.start);
  if (selection.end) params.set('end', addDays(selection.end, 1));
  selection.brandIds.forEach((id) => params.append('brand_id', String(id)));
  selection.categories.forEach((value) => params.append('category', value));
  selection.cities.forEach((value) => params.append('city', value));
  return params;
}

function withExtras(selection: FilterSelection, extras: Record<string, string>): URLSearchParams {
  const params = toQuery(selection);
  Object.entries(extras).forEach(([key, value]) => params.set(key, value));
  return params;
}

export const api = {
  filterOptions: (signal?: AbortSignal) => get<FilterOptions>('/filters/', undefined, signal),

  summary: (selection: FilterSelection, signal?: AbortSignal) =>
    get<Summary>('/summary/', toQuery(selection), signal),

  salesOverTime: (selection: FilterSelection, granularity: Granularity, signal?: AbortSignal) =>
    get<SalesOverTime>('/sales-over-time/', withExtras(selection, { granularity }), signal),

  topBrands: (selection: FilterSelection, sort: SortField, signal?: AbortSignal) =>
    get<TopBrands>('/top-brands/', withExtras(selection, { sort, limit: '20' }), signal),

  topProducts: (
    selection: FilterSelection,
    sort: SortField,
    limit: number,
    offset: number,
    signal?: AbortSignal,
  ) =>
    get<TopProducts>(
      '/top-products/',
      withExtras(selection, { sort, limit: String(limit), offset: String(offset) }),
      signal,
    ),

  productInsights: (productId: number, selection: FilterSelection, signal?: AbortSignal) => {
    // Only the date range is sent: the co-occurrence analysis is deliberately cross-brand.
    const dateOnly: FilterSelection = { ...EMPTY_SELECTION, start: selection.start, end: selection.end };
    return get<ProductInsights>(
      `/products/${productId}/insights/`,
      withExtras(dateOnly, { limit: '8' }),
      signal,
    );
  },
};
