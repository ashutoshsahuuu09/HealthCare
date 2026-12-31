import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { errorMessage } from '../api/client'
import { usersApi } from '../api/endpoints'
import { Badge, EmptyState, ErrorStrip, Spinner } from '../components/Ui'
import { useAuth } from '../store/auth'
import type { Role, User, UserCreate } from '../types'

export function UsersPage() {
  const me = useAuth((state) => state.user)
  const setUser = useAuth((state) => state.setUser)

  const [items, setItems] = useState<User[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState<UserCreate>({
    email: '',
    password: '',
    full_name: '',
    role: 'health_worker',
  })
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    usersApi
      .list({ size: 100 })
      .then((page) => {
        setItems(page.items)
        setTotal(page.total)
      })
      .catch((cause: unknown) => setError(errorMessage(cause)))
      .finally(() => setLoading(false))
  }, [])

  useEffect(load, [load])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setFormError(null)
    try {
      await usersApi.create({ ...form, email: form.email.trim() })
      setFormOpen(false)
      setForm({ email: '', password: '', full_name: '', role: 'health_worker' })
      load()
    } catch (cause) {
      setFormError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  const patch = async (user: User, payload: { role?: Role; is_active?: boolean }) => {
    if (payload.is_active === false && !window.confirm(`Deactivate ${user.email}? Their session ends immediately.`)) {
      return
    }
    if (payload.role && !window.confirm(`Change ${user.email} to ${payload.role}?`)) {
      return
    }
    try {
      const updated = await usersApi.update(user.id, payload)
      setItems((list) => list.map((item) => (item.id === updated.id ? updated : item)))
      if (updated.id === me?.id) setUser(updated) // keep header in sync
      setError(null)
    } catch (cause) {
      // Self-lockout guards answer 409 — surface them instead of failing silently.
      setError(errorMessage(cause))
      load()
    }
  }

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Users</h1>
          <p className="muted">{total} account{total === 1 ? '' : 's'} · administrators only</p>
        </div>
        <div className="page__actions">
          <button type="button" className="btn btn--primary" onClick={() => setFormOpen((value) => !value)}>
            {formOpen ? 'Cancel' : '+ New account'}
          </button>
        </div>
      </header>

      {error && <ErrorStrip message={error} onRetry={load} />}

      {formOpen && (
        <section className="card">
          <h2>Create account</h2>
          <form className="form" onSubmit={submit}>
            <div className="form__row">
              <label className="field">
                <span>Full name *</span>
                <input
                  className="input"
                  required
                  value={form.full_name}
                  onChange={(event) => setForm({ ...form, full_name: event.target.value })}
                />
              </label>
              <label className="field">
                <span>E-mail *</span>
                <input
                  className="input"
                  type="email"
                  required
                  value={form.email}
                  onChange={(event) => setForm({ ...form, email: event.target.value })}
                />
              </label>
            </div>
            <div className="form__row">
              <label className="field">
                <span>Password *</span>
                <input
                  className="input"
                  type="password"
                  required
                  minLength={8}
                  value={form.password}
                  onChange={(event) => setForm({ ...form, password: event.target.value })}
                />
              </label>
              <label className="field">
                <span>Role *</span>
                <select
                  className="input"
                  value={form.role}
                  onChange={(event) => setForm({ ...form, role: event.target.value as Role })}
                >
                  <option value="health_worker">Health worker</option>
                  <option value="admin">Administrator</option>
                </select>
              </label>
            </div>
            {formError && (
              <p className="field-error" role="alert">
                {formError}
              </p>
            )}
            <button className="btn btn--primary" type="submit" disabled={saving}>
              {saving ? 'Creating…' : 'Create account'}
            </button>
          </form>
        </section>
      )}

      {loading ? (
        <Spinner label="Loading accounts…" />
      ) : items.length === 0 ? (
        <EmptyState title="No accounts" />
      ) : (
        <div className="card card--flush">
          <table className="table table--rows">
            <thead>
              <tr>
                <th>Name</th>
                <th>E-mail</th>
                <th>Role</th>
                <th>Status</th>
                <th>Last login</th>
                <th className="right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((user) => (
                <tr key={user.id} className={user.is_active ? '' : 'row--muted'}>
                  <td>
                    {user.full_name}
                    {user.id === me?.id && <span className="muted small"> (you)</span>}
                  </td>
                  <td className="mono small">{user.email}</td>
                  <td>
                    <Badge tone={user.role === 'admin' ? 'info' : 'muted'}>{user.role}</Badge>
                  </td>
                  <td>
                    <Badge tone={user.is_active ? 'ok' : 'bad'}>
                      {user.is_active ? 'active' : 'disabled'}
                    </Badge>
                  </td>
                  <td className="mono small">
                    {user.last_login_at ? new Date(user.last_login_at).toLocaleString() : 'never'}
                  </td>
                  <td className="right">
                    {user.role === 'health_worker' ? (
                      <button
                        type="button"
                        className="btn btn--small"
                        disabled={user.id === me?.id}
                        onClick={() => void patch(user, { role: 'admin' })}
                      >
                        Promote
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn btn--small"
                        disabled={user.id === me?.id}
                        onClick={() => void patch(user, { role: 'health_worker' })}
                      >
                        Demote
                      </button>
                    )}{' '}
                    <button
                      type="button"
                      className={user.is_active ? 'btn btn--small btn--danger' : 'btn btn--small'}
                      disabled={user.id === me?.id}
                      onClick={() => void patch(user, { is_active: !user.is_active })}
                    >
                      {user.is_active ? 'Deactivate' : 'Reactivate'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
