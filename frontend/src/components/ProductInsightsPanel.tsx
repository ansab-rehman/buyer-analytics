import type { ProductInsights } from '../api/types';
import { formatCurrency, formatMultiplier, formatNumber, formatPercent } from '../format';
import { Message } from './Panel';

interface Props {
  productId: number;
  data?: ProductInsights;
  isLoading: boolean;
  error: unknown;
  onClose: () => void;
}

export function ProductInsightsPanel({ productId, data, isLoading, error, onClose }: Props) {
  const partners = data?.frequently_bought_together ?? [];

  return (
    <aside className="drawer" aria-label="Product insights">
      <header className="drawer-head">
        <div>
          <span className="muted small">Product insight</span>
          <h2>{data?.product.name ?? `Product ${productId}`}</h2>
          {data ? (
            <p className="muted small">
              {data.product.brand} · {data.product.category} ·{' '}
              {formatCurrency(data.product.price)} list price
            </p>
          ) : null}
        </div>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Close">
          ×
        </button>
      </header>

      <div className="drawer-body">
        {error ? (
          <Message
            tone="error"
            title="Could not load insights"
            detail={error instanceof Error ? error.message : 'Unexpected error'}
          />
        ) : isLoading || !data ? (
          <div className="skeleton" role="status" aria-label="Loading insights" />
        ) : (
          <>
            <div className="stat-pair">
              <div className="stat">
                <span className="muted small">Orders containing it</span>
                <strong>{formatNumber(data.orders_containing)}</strong>
              </div>
              <div className="stat">
                <span className="muted small">Customers who bought it</span>
                <strong>{formatNumber(data.customers_who_bought)}</strong>
                <span className="muted small">
                  {formatPercent(data.share_of_customers)} of customers in range
                </span>
              </div>
            </div>

            <h3>Frequently bought together</h3>
            <p className="muted small">
              Across all brands, within the selected dates. Ranked by the number of shared
              orders; lift shows how much more often the pair occurs than chance would predict,
              so anything above 1.00x is a genuine affinity rather than a popularity artefact.
            </p>

            {partners.length === 0 ? (
              <Message
                tone="empty"
                title="No co-purchases"
                detail="This product was only ever bought on its own in the selected range."
              />
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Also bought</th>
                    <th className="numeric">Shared orders</th>
                    <th className="numeric">Confidence</th>
                    <th className="numeric">Lift</th>
                  </tr>
                </thead>
                <tbody>
                  {partners.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <span className="product-name">{row.name}</span>
                        <span className="muted small">
                          {row.brand} · {row.category}
                        </span>
                      </td>
                      <td className="numeric strong">{formatNumber(row.co_orders)}</td>
                      <td className="numeric">{formatPercent(row.confidence)}</td>
                      <td className={`numeric ${row.lift >= 1 ? 'positive' : 'muted'}`}>
                        {formatMultiplier(row.lift)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
