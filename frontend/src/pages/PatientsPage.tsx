import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { patientsApi } from '../api/endpoints'
import { Badge, EmptyState, ErrorStrip, Spinner } from '../components/Ui'
import type { Patient, PatientCreate, Sex } from '../types'

const EMPTY_FORM = {
  full_name: '',
  date_of_birth: '',
  sex: 'unknown' as Sex,
  phone: '',
  notes: '',
}

export function PatientsPage() {
  const [query, setQuery] = useState('')
  const [sex, setSex] = useState<Sex | ''>('')
  const [active, setActive] = useState<'true' | 'false' | ''>('')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState<Patient[]>([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Patient | null>(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    patientsApi
      .list({
        q: query.trim() || undefined,
        sex: sex || undefined,
        is_active: active === '' ? undefined : active === 'true',
        page,
        size: 20,
      })
      .then((result) => {
        setItems(result.items)
        setTotal(result.total)
        setPages(result.pages)
      })
      .catch((cause: unknown) => setError(errorMessage(cause)))
      .finally(() => setLoading(false))
  }, [query, sex, active, page])

  // Debounced search: only refetch when the query settles.
  useEffect(() => {
    const timer = setTimeout(load, 250)
    return () => clearTimeout(timer)
  }, [load])

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY_FORM)
    setFormError(null)
    setFormOpen(true)
  }

  const openEdit = (patient: Patient) => {
    setEditing(patient)
    setForm({
      full_name: patient.full_name,
      date_of_birth: patient.date_of_birth,
      sex: patient.sex,
      phone: patient.phone ?? '',
      notes: patient.notes ?? '',
    })
    setFormError(null)
    setFormOpen(true)
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setFormError(null)
    try {
      const payload: PatientCreate = {
        full_name: form.full_name.trim(),
        date_of_birth: form.date_of_birth,
        sex: form.sex,
        phone: form.phone.trim() || null,
        notes: form.notes.trim() || null,
      }
      if (editing) {
        await patientsApi.update(editing.patient_id, { ...payload, is_active: true })
      } else {
        await patientsApi.create(payload)
      }
      setFormOpen(false)
      load()
    } catch (cause) {
      setFormError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  const deactivate = async (patient: Patient) => {
    if (!window.confirm(`Archive ${patient.full_name} (${patient.patient_id})?`)) return
    try {
      await patientsApi.remove(patient.patient_id)
      load()
    } catch (cause) {
      setError(errorMessage(cause))
    }
  }

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Patients</h1>
          <p className="muted">{total} record{total === 1 ? '' : 's'}</p>
        </div>
        <div className="page__actions">
          <button type="button" className="btn btn--primary" onClick={openCreate}>
            + New patient
          </button>
        </div>
      </header>

      <div className="filters">
        <input
          className="input input--search"
          placeholder="Search name or code…"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value)
            setPage(1)
          }}
        />
        <select
          className="input input--select"
          value={sex}
          onChange={(event) => {
            setSex(event.target.value as Sex | '')
            setPage(1)
          }}
        >
          <option value="">Any sex</option>
          <option value="female">Female</option>
          <option value="male">Male</option>
          <option value="other">Other</option>
          <option value="unknown">Unknown</option>
        </select>
        <select
          className="input input--select"
          value={active}
          onChange={(event) => {
            setActive(event.target.value as 'true' | 'false' | '')
            setPage(1)
          }}
        >
          <option value="">Active + archived</option>
          <option value="true">Active only</option>
          <option value="false">Archived only</option>
        </select>
      </div>

      {error && <ErrorStrip message={error} onRetry={load} />}

      {loading ? (
        <Spinner label="Loading patients…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No patients match these filters"
          hint="Adjust the search, or create a new record."
          action={
            <button type="button" className="btn btn--small" onClick={openCreate}>
              New patient
            </button>
          }
        />
      ) : (
        <div className="card card--flush">
          <table className="table table--rows">
            <thead>
              <tr>
                <th>Code</th>
                <th>Name</th>
                <th>Date of birth</th>
                <th>Sex</th>
                <th>Phone</th>
                <th>Status</th>
                <th className="right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((patient) => (
                <tr key={patient.id} className={patient.is_active ? '' : 'row--muted'}>
                  <td className="mono">{patient.patient_id}</td>
                  <td>
                    <Link className="linklike" to={`/patients/${patient.patient_id}`}>
                      {patient.full_name}
                    </Link>
                  </td>
                  <td>{patient.date_of_birth}</td>
                  <td>{patient.sex}</td>
                  <td className="mono small">{patient.phone ?? '—'}</td>
                  <td>
                    <Badge tone={patient.is_active ? 'ok' : 'muted'}>
                      {patient.is_active ? 'active' : 'archived'}
                    </Badge>
                  </td>
                  <td className="right">
                    <button type="button" className="btn btn--small" onClick={() => openEdit(patient)}>
                      Edit
                    </button>{' '}
                    {patient.is_active && (
                      <button
                        type="button"
                        className="btn btn--small btn--danger"
                        onClick={() => void deactivate(patient)}
                      >
                        Archive
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 && (
        <div className="pager">
          <button
            type="button"
            className="btn btn--small"
            disabled={page <= 1}
            onClick={() => setPage((value) => value - 1)}
          >
            ← Previous
          </button>
          <span className="muted small">
            Page {page} of {pages}
          </span>
          <button
            type="button"
            className="btn btn--small"
            disabled={page >= pages}
            onClick={() => setPage((value) => value + 1)}
          >
            Next →
          </button>
        </div>
      )}

      {formOpen && (
        <div className="modal-backdrop" role="presentation" onClick={() => setFormOpen(false)}>
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label={editing ? 'Edit patient' : 'New patient'}
            onClick={(event) => event.stopPropagation()}
          >
            <h2>{editing ? `Edit ${editing.patient_id}` : 'New patient'}</h2>
            <form className="form" onSubmit={submit}>
              <label className="field">
                <span>Full name *</span>
                <input
                  className="input"
                  required
                  value={form.full_name}
                  onChange={(event) => setForm({ ...form, full_name: event.target.value })}
                  placeholder="Jane Doe"
                />
              </label>

              <div className="form__row">
                <label className="field">
                  <span>Date of birth *</span>
                  <input
                    className="input"
                    type="date"
                    required
                    value={form.date_of_birth}
                    onChange={(event) => setForm({ ...form, date_of_birth: event.target.value })}
                  />
                </label>
                <label className="field">
                  <span>Sex *</span>
                  <select
                    className="input"
                    value={form.sex}
                    onChange={(event) => setForm({ ...form, sex: event.target.value as Sex })}
                  >
                    <option value="female">Female</option>
                    <option value="male">Male</option>
                    <option value="other">Other</option>
                    <option value="unknown">Unknown</option>
                  </select>
                </label>
              </div>

              <label className="field">
                <span>Phone</span>
                <input
                  className="input"
                  value={form.phone}
                  onChange={(event) => setForm({ ...form, phone: event.target.value })}
                  placeholder="optional"
                />
              </label>

              <label className="field">
                <span>Notes</span>
                <textarea
                  className="input"
                  rows={3}
                  value={form.notes}
                  onChange={(event) => setForm({ ...form, notes: event.target.value })}
                  placeholder="optional clinical notes"
                />
              </label>

              {formError && (
                <p className="field-error" role="alert">
                  {formError}
                </p>
              )}

              <div className="modal__actions">
                <button type="button" className="btn" onClick={() => setFormOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={saving}>
                  {saving ? 'Saving…' : editing ? 'Save changes' : 'Create patient'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
