import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <div className="page">
      <div className="empty">
        <p className="empty__title">Page not found</p>
        <p className="empty__hint">That URL does not exist in this application.</p>
        <Link className="btn btn--small" to="/dashboard">
          Back to dashboard
        </Link>
      </div>
    </div>
  )
}
