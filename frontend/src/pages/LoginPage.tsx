import { useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { DisclaimerBanner } from '../components/DisclaimerBanner'
import { useAuth } from '../store/auth'

const DEMO_ACCOUNTS = [
  { label: 'Administrator', email: 'admin@screening.example.com', password: 'Admin@12345' },
  { label: 'Health worker', email: 'worker@screening.example.com', password: 'Worker@12345' },
]

export function LoginPage() {
  const login = useAuth((state) => state.login)
  const token = useAuth((state) => state.token)
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? '/dashboard'

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (token) return <Navigate to={from} replace />

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(email.trim(), password)
      navigate(from, { replace: true })
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth">
      <div className="auth__card">
        <div className="auth__brand">
          <span className="topbar__mark" aria-hidden="true">
            H
          </span>
          <div>
            <h1>HealthCare</h1>
            <p className="muted">Diabetic retinopathy &amp; ECG screening aid</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="form" noValidate>
          <label className="field">
            <span>E-mail</span>
            <input
              className="input"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@clinic.org"
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="••••••••"
            />
          </label>

          {error && (
            <p className="field-error" role="alert">
              {error}
            </p>
          )}

          <button className="btn btn--primary btn--block" type="submit" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <div className="auth__demo">
          <p className="muted small">Demo accounts (seeded database):</p>
          {DEMO_ACCOUNTS.map((account) => (
            <button
              key={account.email}
              type="button"
              className="chip"
              onClick={() => {
                setEmail(account.email)
                setPassword(account.password)
                setError(null)
              }}
            >
              <strong>{account.label}</strong> · {account.email}
            </button>
          ))}
        </div>

        <DisclaimerBanner compact />
      </div>
    </div>
  )
}
