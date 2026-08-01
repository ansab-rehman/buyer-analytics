import type { Summary } from '../api/types';
import { formatCurrency, formatNumber } from '../format';
import { Message } from './Panel';

interface Props {
  summary?: Summary;
  isLoading: boolean;
  error?: unknown;
}

export function KpiCards({ summary, isLoading, error }: Props) {
  if (error) {
    return (
      <Message
        tone="error"
        title="Could not load summary"
        detail={error instanceof Error ? error.message : 'Unexpected error'}
      />
    );
  }

  const cards = [
    { label: 'Revenue', value: summary ? formatCurrency(summary.revenue) : null },
    { label: 'Orders', value: summary ? formatNumber(summary.orders) : null },
    { label: 'Units sold', value: summary ? formatNumber(summary.units) : null },
    { label: 'Avg order value', value: summary ? formatCurrency(summary.avg_order_value) : null },
    { label: 'Customers', value: summary ? formatNumber(summary.customers) : null },
  ];

  return (
    <div className="kpi-row">
      {cards.map((card) => (
        <div className="kpi" key={card.label}>
          <span className="kpi-label">{card.label}</span>
          {isLoading || card.value === null ? (
            <span className="kpi-value kpi-loading">—</span>
          ) : (
            <span className="kpi-value">{card.value}</span>
          )}
        </div>
      ))}
    </div>
  );
}
