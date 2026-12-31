import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { patientsApi } from '../api/endpoints'
import { DisclaimerBanner } from '../components/DisclaimerBanner'
import { Badge, EmptyState, ErrorStrip, Spinner } from '../components/Ui'
import { useAuth } from '../store/auth'
import { useScreenings } from '../store/screenings'
import { BEAT_NAMES, drGradeLabel } from '../lib/mockPredict'
import type { Patient } from '../types'

export function PatientDetailPage() {
  const { code = '' } = useParams()
  const user = useAuth((state) => state.user)
  const history = useScreenings((state) => state.items)

  const [patient, setPatient] = useState<Patient | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    patientsApi
      .get(code)
      .then(setPatient)
      .catch((cause: unknown) => setError(errorMessage(cause)))
      .finally(() => setLoading(false))
  }, [code])

  useEffect(load, [load])

  const screenings = history
    .filter((item) => item.patient_code === code)
    .sort((a, b) => b.created_at.localeCompare(a.created_at))

  if (loading) {
    return (
      <div className="page">
        <Spinner label="Loading patient…" />
      </div>
    )
  }

  if (error || !patient) {
    return (
      <div className="page">
        <ErrorStrip message={error ?? 'Patient not found (or you do not own this record).'} onRetry={load} />
        <Link className="btn" to="/patients">
          ← Back to patients
        </Link>
      </div>
    )
  }

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <p className="crumbs">
            <Link className="linklike" to="/patients">
              Patients
            </Link>{' '}
            / <span className="mono">{patient.patient_id}</span>
          </p>
          <h1>{patient.full_name}</h1>
          <p className="muted">
            {patient.sex} · born {patient.date_of_birth} ·{' '}
            <Badge tone={patient.is_active ? 'ok' : 'muted'}>
              {patient.is_active ? 'active' : 'archived'}
            </Badge>
          </p>
        </div>
        <div className="page__actions">
          <Link className="btn btn--primary" to={`/screening/dr?patient=${patient.patient_id}`}>
            Retina screening
          </Link>
          <Link className="btn" to={`/screening/ecg?patient=${patient.patient_id}`}>
            ECG screening
          </Link>
        </div>
      </header>

      <DisclaimerBanner />

      <div className="grid grid--2">
        <section className="card">
          <h2>Record</h2>
          <dl className="dl">
            <div>
              <dt>Patient code</dt>
              <dd className="mono">{patient.patient_id}</dd>
            </div>
            <div>
              <dt>Phone</dt>
              <dd className="mono">{patient.phone ?? '—'}</dd>
            </div>
            <div>
              <dt>Created</dt>
              <dd>{new Date(patient.created_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt>Last updated</dt>
              <dd>{new Date(patient.updated_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt>Recorded by</dt>
              <dd className="mono small">{patient.created_by}</dd>
            </div>
          </dl>
          {patient.notes && (
            <>
              <h3>Notes</h3>
              <p className="notes">{patient.notes}</p>
            </>
          )}
          {user?.role === 'admin' && (
            <p className="muted small">
              Administrators can see every record; health workers only see their own.
            </p>
          )}
        </section>

        <section className="card">
          <h2>Screening history ({screenings.length})</h2>
          {screenings.length === 0 ? (
            <EmptyState
              title="No screenings for this patient yet"
              hint="Dummy results appear here once you run a screening in this session."
              action={
                <Link className="btn btn--small" to={`/screening/dr?patient=${patient.patient_id}`}>
                  Start screening
                </Link>
              }
            />
          ) : (
            <ul className="screening-list">
              {screenings.map((item) => (
                <li key={item.id} className="screening-item">
                  <div className="screening-item__main">
                    <strong>{item.type === 'dr' ? 'Retinopathy grading' : 'ECG beat classification'}</strong>
                    <span className="muted small">
                      {new Date(item.created_at).toLocaleString()} · {item.filename}
                    </span>
                  </div>
                  <div className="screening-item__result">
                    {item.result.kind === 'dr' ? (
                      <>
                        <Badge tone={item.result.grade >= 3 ? 'warn' : 'ok'}>
                          Grade {item.result.grade} · {drGradeLabel(item.result.grade)}
                        </Badge>
                        <span className="muted small">
                          {(item.result.confidence * 100).toFixed(1)}% confidence
                        </span>
                      </>
                    ) : (
                      <>
                        <Badge tone={item.result.flagged_total > 0 ? 'warn' : 'ok'}>
                          {item.result.flagged_total} flagged / {item.result.total_beats}
                        </Badge>
                        <span className="muted small">
                          {Object.entries(item.result.counts)
                            .filter(([, count]) => count > 0)
                            .map(([label, count]) => `${BEAT_NAMES[label as keyof typeof BEAT_NAMES]} ${count}`)
                            .join(' · ')}
                        </span>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
