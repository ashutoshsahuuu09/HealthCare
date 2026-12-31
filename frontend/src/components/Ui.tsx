import type { ReactNode } from 'react'

export type Tone = 'ok' | 'warn' | 'bad' | 'muted' | 'info'

/** Small status pill used across tables and result headers. */
export function Badge({ tone = 'muted', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge badge--${tone}`}>{children}</span>
}

export function Spinner({ label = 'Working…' }: { label?: string }) {
  return (
    <span className="inline-spinner" role="status">
      <span className="spinner" aria-hidden="true" /> {label}
    </span>
  )
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string
  hint?: string
  action?: ReactNode
}) {
  return (
    <div className="empty">
      <p className="empty__title">{title}</p>
      {hint && <p className="empty__hint">{hint}</p>}
      {action}
    </div>
  )
}

/** Consistent error strip for API failures inside pages. */
export function ErrorStrip({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="error-strip" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="btn btn--small" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  )
}
