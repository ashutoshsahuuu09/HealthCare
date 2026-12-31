import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { auditApi, patientsApi, type AuditLog } from '../api/endpoints'
import { errorMessage } from '../api/client'
import { DisclaimerBanner } from '../components/DisclaimerBanner'
import { Badge, EmptyState, ErrorStrip, Spinner } from '../components/Ui'
import { useAuth } from '../store/auth'
import { useScreenings } from '../store/screenings'
import { drGradeLabel } from '../lib/mockPredict'
import type { Patient } from '../types'

const GRADE_COLORS = ['#16a34a', '#65a30d', '#eab308', '#f97316', '#dc2626']

export function DashboardPage() {
  const user = useAuth((state) => state.user)
  const screenings = useScreenings((state) => state.items)

  const [patients, setPatients] = useState<Patient[]>([])
  const [patientTotal, setPatientTotal] = useState(0)
  const [activeTotal, setActiveTotal] = useState(0)
  const [activity, setActivity] = useState<AuditLog[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    setError(null)
    Promise.all([
      patientsApi.list({ size: 5, is_active: true }),
      patientsApi.list({ size: 1 }),
      patientsApi.list({ size: 1, is_active: false }),
      user?.role === 'admin'
        ? auditApi.list({ size: 8 })
        : Promise.resolve({ items: [], total: 0, page: 1, size: 8, pages: 0 }),
    ])
      .then(([recent, all, inactive, audit]) => {
        setPatients(recent.items)
        setPatientTotal(all.total)
        setActiveTotal(inactive.total)
        setActivity(audit.items)
      })
      .catch((cause: unknown) => setError(errorMessage(cause)))
      .finally(() => setLoading(false))
  }

  useEffect(load, []) // eslint-disable-line react-hooks/exhaustive-deps

  // --- derived metrics from the dummy screening store ----------------------
  const drScreenings = screenings.filter((item) => item.type === 'dr')
  const ecgScreenings = screenings.filter((item) => item.type === 'ecg')
  const gradeCounts = [0, 1, 2, 3, 4].map((grade) => ({
    grade,
    label: `Grade ${grade}`,
    count: drScreenings.filter(
      (item) => item.result.kind === 'dr' && item.result.grade === grade,
    ).length,
  }))
  const flaggedDr = drScreenings.filter(
    (item) => item.result.kind === 'dr' && item.result.grade >= 3,
  ).length
  const flaggedEcg = ecgScreenings.reduce(
    (sum, item) => (item.result.kind === 'ecg' ? sum + item.result.flagged_total : sum),
    0,
  )
  const flaggedCases = flaggedDr + (flaggedEcg > 0 ? ecgScreenings.length : 0)

  if (loading && !patients.length && !error) {
    return (
      <div className="page">
        <Spinner label="Loading dashboard…" />
      </div>
    )
  }

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Dashboard</h1>
          <p className="muted">
            Welcome back, {user?.full_name?.split(' ')[0] ?? 'there'}.
          </p>
        </div>
        <div className="page__actions">
          <Link className="btn btn--primary" to="/screening/dr">
            New retina screening
          </Link>
          <Link className="btn" to="/screening/ecg">
            New ECG screening
          </Link>
        </div>
      </header>

      <DisclaimerBanner />

      {error && <ErrorStrip message={error} onRetry={load} />}

      <section className="stats">
        <Stat label="Patients on record" value={patientTotal} hint={`${activeTotal} active`} />
        <Stat label="Screenings (session)" value={screenings.length} hint={`${drScreenings.length} retina · ${ecgScreenings.length} ECG`} />
        <Stat
          label="Flagged for review"
          value={flaggedCases}
          hint="grade ≥ 3 or abnormal beats"
          tone={flaggedCases > 0 ? 'warn' : 'ok'}
        />
        <Stat
          label="Abnormal beats marked"
          value={flaggedEcg}
          hint="across all ECG strips"
          tone={flaggedEcg > 0 ? 'warn' : 'ok'}
        />
      </section>

      <div className="grid grid--2">
        <section className="card">
          <h2>Retinopathy grades (this session)</h2>
          {drScreenings.length === 0 ? (
            <EmptyState
              title="No retina screenings yet"
              hint="Run a dummy screening to populate this chart."
              action={
                <Link className="btn btn--small" to="/screening/dr">
                  Start retina screening
                </Link>
              }
            />
          ) : (
            <div className="chart">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={gradeCounts} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip
                    cursor={{ fill: 'rgba(15,23,42,0.06)' }}
                    formatter={(value, _name, payload) => [
                      `${value ?? 0} screening${Number(value) === 1 ? '' : 's'}`,
                      `Grade ${payload?.payload?.grade} · ${drGradeLabel(
                        (payload?.payload?.grade ?? 0) as 0,
                      )}`,
                    ]}
                  />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {gradeCounts.map((entry) => (
                      <Cell key={entry.grade} fill={GRADE_COLORS[entry.grade]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="card">
          <h2>Recent patients</h2>
          {patients.length === 0 ? (
            <EmptyState
              title="No active patients yet"
              hint="Create the first record from the Patients page."
              action={
                <Link className="btn btn--small" to="/patients">
                  Add a patient
                </Link>
              }
            />
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Name</th>
                  <th>Sex</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {patients.map((patient) => (
                  <tr key={patient.id}>
                    <td className="mono">{patient.patient_id}</td>
                    <td>{patient.full_name}</td>
                    <td>{patient.sex}</td>
                    <td className="right">
                      <Link className="linklike" to={`/patients/${patient.patient_id}`}>
                        open
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      <section className="card">
        <h2>Recent activity {user?.role !== 'admin' && <span className="muted small">(administrators only)</span>}</h2>
        {user?.role !== 'admin' ? (
          <EmptyState title="Audit trail is restricted" hint="Only administrators can review system activity." />
        ) : activity.length === 0 ? (
          <EmptyState title="No activity recorded yet" />
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>When</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Target</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {activity.map((entry) => (
                <tr key={entry.id}>
                  <td className="mono small">{new Date(entry.created_at).toLocaleString()}</td>
                  <td className="mono">{entry.action}</td>
                  <td>{entry.actor_email ?? '—'}</td>
                  <td className="mono small">{entry.resource_id ?? '—'}</td>
                  <td>
                    <Badge tone={entry.status === 'success' ? 'ok' : 'bad'}>{entry.status}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}

function Stat({
  label,
  value,
  hint,
  tone = 'plain',
}: {
  label: string
  value: number
  hint?: string
  tone?: 'plain' | 'ok' | 'warn'
}) {
  return (
    <div className={`stat${tone !== 'plain' ? ` stat--${tone}` : ''}`}>
      <span className="stat__value">{value}</span>
      <span className="stat__label">{label}</span>
      {hint && <span className="stat__hint">{hint}</span>}
    </div>
  )
}
