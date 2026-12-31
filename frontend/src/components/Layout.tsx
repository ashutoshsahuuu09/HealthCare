import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../store/auth'
import { useScreenings } from '../store/screenings'

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: '▤' },
  { to: '/patients', label: 'Patients', icon: '👤' },
  { to: '/screening/dr', label: 'Retina screening', icon: '◉' },
  { to: '/screening/ecg', label: 'ECG screening', icon: '〜' },
  { to: '/history', label: 'History', icon: '🕘' },
]

export function Layout() {
  const user = useAuth((state) => state.user)
  const logout = useAuth((state) => state.logout)
  const clearScreenings = useScreenings((state) => state.clear)
  const navigate = useNavigate()

  const onLogout = () => {
    clearScreenings()
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar__brand">
          <span className="topbar__mark" aria-hidden="true">
            H
          </span>
          <span className="topbar__name">
            HealthCare <em>· screening aid</em>
          </span>
        </div>

        <nav className="topbar__nav" aria-label="Primary">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `navlink${isActive ? ' navlink--active' : ''}`}
            >
              <span aria-hidden="true">{item.icon}</span> {item.label}
            </NavLink>
          ))}
          {user?.role === 'admin' && (
            <NavLink
              to="/users"
              className={({ isActive }) => `navlink${isActive ? ' navlink--active' : ''}`}
            >
              <span aria-hidden="true">⚙</span> Users
            </NavLink>
          )}
        </nav>

        <div className="topbar__user">
          <div className="topbar__who">
            <span className="avatar" aria-hidden="true">
              {(user?.full_name || user?.email || '?').slice(0, 1).toUpperCase()}
            </span>
            <span className="topbar__meta">
              <strong>{user?.full_name}</strong>
              <small>
                {user?.role === 'admin' ? 'Administrator' : 'Health worker'}
              </small>
            </span>
          </div>
          <button type="button" className="btn btn--ghost" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </header>

      <main className="content">
        <Outlet />
      </main>

      <footer className="footer">
        <span>HealthCare · final-year project · dummy predictions (phase 3)</span>
        <span className="footer__note">
          Screening aid, not a medical diagnosis.
        </span>
      </footer>
    </div>
  )
}
