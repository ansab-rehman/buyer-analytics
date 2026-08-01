import type { TopBrands } from '../api/types';
import { formatCurrency, formatNumber, formatPercent } from '../format';
import { Panel } from './Panel';

interface Props {
  data?: TopBrands;
  isLoading: boolean;
  error: unknown;
  selectedBrandIds: number[];
  onSelectBrand: (id: number) => void;
}

/**
 * Rendered as plain divs rather than a chart library bar chart: the rows need to be
 * clickable, labelled and show three numbers each, which a simple flex row does better.
 * Clicking a brand drills the whole dashboard into it.
 */
export function TopBrandsChart({
  data,
  isLoading,
  error,
  selectedBrandIds,
  onSelectBrand,
}: Props) {
  const rows = data?.results ?? [];
  const maxRevenue = Math.max(...rows.map((row) => row.revenue), 1);

  return (
    <Panel
      title="Top brands"
      subtitle="Click a brand to drill the whole dashboard into it"
      isLoading={isLoading}
      error={error}
      isEmpty={rows.length === 0}
    >
      <ul className="bar-list">
        {rows.map((row) => {
          const selected = selectedBrandIds.includes(row.id);
          return (
            <li key={row.id}>
              <button
                type="button"
                className={`bar-row ${selected ? 'bar-row-on' : ''}`}
                onClick={() => onSelectBrand(row.id)}
                aria-pressed={selected}
              >
                <span className="bar-label">
                  {row.name}
                  {selected ? <span className="pill">filtered</span> : null}
                </span>
                <span className="bar-track">
                  <span
                    className="bar-fill"
                    style={{ width: `${(row.revenue / maxRevenue) * 100}%` }}
                  />
                </span>
                <span className="bar-values">
                  <strong>{formatCurrency(row.revenue, true)}</strong>
                  <span className="muted">
                    {formatPercent(row.share_of_revenue)} · {formatNumber(row.units)} units
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
