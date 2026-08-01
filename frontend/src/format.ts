import type { Granularity } from './api/types';

const compactCurrency = new Intl.NumberFormat('en-PK', {
  notation: 'compact',
  maximumFractionDigits: 1,
});
const fullNumber = new Intl.NumberFormat('en-PK', { maximumFractionDigits: 0 });

/** Prices in the dataset are Pakistani rupees. */
export function formatCurrency(value: number, compact = false): string {
  return compact ? `Rs ${compactCurrency.format(value)}` : `Rs ${fullNumber.format(value)}`;
}

export function formatNumber(value: number): string {
  return fullNumber.format(value);
}

export function formatPercent(ratio: number, digits = 1): string {
  return `${(ratio * 100).toFixed(digits)}%`;
}

export function formatMultiplier(value: number): string {
  return `${value.toFixed(2)}x`;
}

/** Buckets always arrive as the ISO date the period starts on. */
export function formatPeriod(period: string, granularity: Granularity): string {
  const date = new Date(`${period}T00:00:00Z`);
  const options: Intl.DateTimeFormatOptions = { timeZone: 'UTC' };
  if (granularity === 'month') {
    return date.toLocaleDateString('en-GB', { ...options, month: 'short', year: 'numeric' });
  }
  const label = date.toLocaleDateString('en-GB', { ...options, day: 'numeric', month: 'short' });
  return granularity === 'week' ? `w/c ${label}` : label;
}

export function formatDate(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', {
    timeZone: 'UTC',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}
