import type { ReactNode } from 'react';

import { ApiError } from '../api/client';

interface PanelProps {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  isLoading?: boolean;
  error?: unknown;
  isEmpty?: boolean;
  emptyMessage?: string;
  children: ReactNode;
}

/**
 * Every panel routes loading, error and empty through one place, so "no data" always reads
 * as a deliberate answer rather than a chart that failed to draw.
 */
export function Panel({
  title,
  subtitle,
  actions,
  isLoading,
  error,
  isEmpty,
  emptyMessage = 'No sales match these filters.',
  children,
}: PanelProps) {
  return (
    <section className="panel">
      <header className="panel-head">
        <div>
          <h2>{title}</h2>
          {subtitle ? <p className="panel-subtitle">{subtitle}</p> : null}
        </div>
        {actions ? <div className="panel-actions">{actions}</div> : null}
      </header>
      <div className="panel-body">
        {error ? (
          <Message tone="error" title="Could not load this panel" detail={describe(error)} />
        ) : isLoading ? (
          <div className="skeleton" role="status" aria-label={`Loading ${title}`} />
        ) : isEmpty ? (
          <Message tone="empty" title="Nothing to show" detail={emptyMessage} />
        ) : (
          children
        )}
      </div>
    </section>
  );
}

function describe(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Unexpected error';
}

export function Message({
  tone,
  title,
  detail,
}: {
  tone: 'error' | 'empty';
  title: string;
  detail: string;
}) {
  return (
    <div className={`message message-${tone}`}>
      <strong>{title}</strong>
      <span>{detail}</span>
    </div>
  );
}
