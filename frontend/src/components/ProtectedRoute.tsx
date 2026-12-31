import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../store/auth'

/**
 * Gate for every authenticated route.
 *
 * While `hydrate()` is still validating a stored token we show a spinner
 * instead of flashing the login page at returning users.
 */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const token = useAuth((state) => state.token)
  const user = useAuth((state) => state.user)
  const hydrating = useAuth((state) => state.hydrating)
  const location = useLocation()

  if (!token) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (hydrating && !user) {
    return (
      <div className="route-loading" role="status">
        <span className="spinner" aria-hidden="true" />
        Restoring session…
      </div>
    )
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}
