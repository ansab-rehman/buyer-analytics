import type { SortField, TopProducts } from '../api/types';
import { formatCurrency, formatNumber } from '../format';
import { Panel } from './Panel';

const SORTS: { key: SortField; label: string }[] = [
  { key: 'revenue', label: 'Revenue' },
  { key: 'units', label: 'Units' },
  { key: 'orders', label: 'Orders' },
];

interface Props {
  data?: TopProducts;
  isLoading: boolean;
  error: unknown;
  sort: SortField;
  onSortChange: (sort: SortField) => void;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  selectedProductId: number | null;
  onSelectProduct: (id: number) => void;
}

export function TopProductsTable({
  data,
  isLoading,
  error,
  sort,
  onSortChange,
  page,
  pageSize,
  onPageChange,
  selectedProductId,
  onSelectProduct,
}: Props) {
  const rows = data?.results ?? [];
  const total = data?.total ?? 0;
  const pageCount = Math.max(Math.ceil(total / pageSize), 1);
  const firstRank = page * pageSize + 1;

  return (
    <Panel
      title="Top products"
      subtitle="Click a product for its co-purchase analysis"
      isLoading={isLoading}
      error={error}
      isEmpty={rows.length === 0}
      actions={
        <div className="toggle-group">
          {SORTS.map((option) => (
            <button
              key={option.key}
              type="button"
              className={`toggle ${sort === option.key ? 'toggle-on' : ''}`}
              onClick={() => onSortChange(option.key)}
            >
              {option.label}
            </button>
          ))}
        </div>
      }
    >
      <table className="data-table">
        <thead>
          <tr>
            <th className="numeric">#</th>
            <th>Product</th>
            <th>Brand</th>
            <th className="numeric">Units</th>
            <th className="numeric">Orders</th>
            <th className="numeric">Revenue</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr
              key={row.id}
              className={selectedProductId === row.id ? 'row-on' : ''}
              onClick={() => onSelectProduct(row.id)}
              tabIndex={0}
              role="button"
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onSelectProduct(row.id);
                }
              }}
            >
              <td className="numeric muted">{firstRank + index}</td>
              <td>
                <span className="product-name">{row.name}</span>
                <span className="muted small">{row.category}</span>
              </td>
              <td>{row.brand}</td>
              <td className="numeric">{formatNumber(row.units)}</td>
              <td className="numeric">{formatNumber(row.orders)}</td>
              <td className="numeric strong">{formatCurrency(row.revenue)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="pager">
        <span className="muted small">
          {total === 0
            ? 'No products'
            : `${firstRank}–${Math.min(firstRank + rows.length - 1, total)} of ${total}`}
        </span>
        <div className="pager-buttons">
          <button
            type="button"
            className="toggle"
            disabled={page === 0}
            onClick={() => onPageChange(page - 1)}
          >
            Previous
          </button>
          <button
            type="button"
            className="toggle"
            disabled={page >= pageCount - 1}
            onClick={() => onPageChange(page + 1)}
          >
            Next
          </button>
        </div>
      </div>
    </Panel>
  );
}
