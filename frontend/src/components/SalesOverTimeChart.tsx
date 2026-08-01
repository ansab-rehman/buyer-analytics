import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import type { Granularity, SalesOverTime } from '../api/types';
import { formatCurrency, formatNumber, formatPeriod } from '../format';
import { Panel } from './Panel';

type Metric = 'revenue' | 'orders' | 'units';

const METRICS: { key: Metric; label: string }[] = [
  { key: 'revenue', label: 'Revenue' },
  { key: 'orders', label: 'Orders' },
  { key: 'units', label: 'Units' },
];

const GRANULARITIES: Granularity[] = ['day', 'week', 'month'];

interface Props {
  data?: SalesOverTime;
  isLoading: boolean;
  error: unknown;
  granularity: Granularity;
  onGranularityChange: (value: Granularity) => void;
}

export function SalesOverTimeChart({
  data,
  isLoading,
  error,
  granularity,
  onGranularityChange,
}: Props) {
  const [metric, setMetric] = useState<Metric>('revenue');
  const buckets = data?.buckets ?? [];
  // Buckets are zero-filled by the API, so "all zeroes" is a real answer, not missing data.
  const hasSales = buckets.some((bucket) => bucket.revenue > 0);

  const format = (value: number) =>
    metric === 'revenue' ? formatCurrency(value, true) : formatNumber(value);

  return (
    <Panel
      title="Sales over time"
      subtitle={
        buckets.length === 0
          ? 'Select a date range that contains at least one day.'
          : `${buckets.length} ${granularity} buckets${hasSales ? '' : ' — no sales in this selection'}`
      }
      isLoading={isLoading}
      error={error}
      isEmpty={buckets.length === 0}
      emptyMessage="This date range is empty. Widen it to see sales."
      actions={
        <div className="toggle-set">
          <div className="toggle-group">
            {METRICS.map((option) => (
              <button
                key={option.key}
                type="button"
                className={`toggle ${metric === option.key ? 'toggle-on' : ''}`}
                onClick={() => setMetric(option.key)}
              >
                {option.label}
              </button>
            ))}
          </div>
          <div className="toggle-group">
            {GRANULARITIES.map((option) => (
              <button
                key={option}
                type="button"
                className={`toggle ${granularity === option ? 'toggle-on' : ''}`}
                onClick={() => onGranularityChange(option)}
              >
                {option[0].toUpperCase() + option.slice(1)}
              </button>
            ))}
          </div>
        </div>
      }
    >
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={buckets} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis
            dataKey="period"
            tickFormatter={(period: string) => formatPeriod(period, granularity)}
            stroke="var(--muted)"
            fontSize={12}
            minTickGap={24}
          />
          <YAxis tickFormatter={format} stroke="var(--muted)" fontSize={12} width={70} />
          <Tooltip
            contentStyle={{
              background: 'var(--surface-raised)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              color: 'var(--text)',
            }}
            labelFormatter={(period) => formatPeriod(String(period), granularity)}
            formatter={(value) => {
              const amount = Number(value ?? 0);
              return [
                metric === 'revenue' ? formatCurrency(amount) : formatNumber(amount),
                METRICS.find((option) => option.key === metric)?.label ?? '',
              ];
            }}
          />
          {/* Animation is off: the chart re-renders on every filter change, and replaying a
              grow-in transition each time makes the dashboard feel slower than it is. */}
          <Bar
            dataKey={metric}
            fill="var(--accent)"
            radius={[3, 3, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </Panel>
  );
}
