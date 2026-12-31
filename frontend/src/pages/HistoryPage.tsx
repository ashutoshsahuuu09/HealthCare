import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, EmptyState } from '../components/Ui'
import { DisclaimerBanner } from '../components/DisclaimerBanner'
import { BEAT_NAMES, drGradeLabel } from '../lib/mockPredict'
import { useScreenings } from '../store/screenings'
import type { MockScreening } from '../types'

type Filter = 'all' | 'dr' | 'ecg'

export function HistoryPage() {
  const items = useScreenings((state) => state.items)
  const [filter, setFilter] = useState<Filter>('all')
  const [openId, setOpenId] = useState<string | null>(null)

  const visible = items
    .filter((item) => filter === 'all' || item.type === filter)
    .sort((a, b) => b.created_at.localeCompare(a.created_at))

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Screening history</h1>
          <p className="muted">
            {items.length} screening{items.length === 1 ? '' : 's'} recorded in this session
            (dummy results until phase 5).
          </p>
        </div>
        <div className="page__actions">
          <div className="segmented">
            {(['all', 'dr', 'ecg'] as Filter[]).map((value) => (
              <button
                key={value}
                type="button"
                className={filter === value ? 'segmented__btn segmented__btn--active' : 'segmented__btn'}
                onClick={() => setFilter(value)}
              >
                {value === 'all' ? 'All' : value === 'dr' ? 'Retina' : 'ECG'}
              </button>
            ))}
          </div>
        </div>
      </header>

      <DisclaimerBanner compact />

      {visible.length === 0 ? (
        <EmptyState
          title="No screenings yet"
          hint="Run a retina or ECG screening and save the result to see it here."
          action={
            <div className="page__actions">
              <Link className="btn btn--small" to="/screening/dr">
                Retina screening
              </Link>
              <Link className="btn btn--small" to="/screening/ecg">
                ECG screening
              </Link>
            </div>
          }
        />
      ) : (
        <div className="card card--flush">
          <table className="table table--rows">
            <thead>
              <tr>
                <th>When</th>
                <th>Type</th>
                <th>Patient</th>
                <th>File</th>
                <th>Result</th>
                <th className="right">Detail</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((item) => (
                <Fragment key={item.id}>
                  <tr>
                    <td className="mono small">{new Date(item.created_at).toLocaleString()}</td>
                    <td>{item.type === 'dr' ? 'Retina' : 'ECG'}</td>
                    <td>
                      <Link className="linklike" to={`/patients/${item.patient_code}`}>
                        {item.patient_name}
                      </Link>
                      <span className="muted small"> {item.patient_code}</span>
                    </td>
                    <td className="small">{item.filename}</td>
                    <td>{summary(item)}</td>
                    <td className="right">
                      <button
                        type="button"
                        className="btn btn--small"
                        onClick={() => setOpenId(openId === item.id ? null : item.id)}
                      >
                        {openId === item.id ? 'Hide' : 'Show'}
                      </button>
                    </td>
                  </tr>
                  {openId === item.id && (
                    <tr key={`${item.id}-detail`}>
                      <td colSpan={6}>{detail(item)}</td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function summary(item: MockScreening) {
  if (item.result.kind === 'dr') {
    const grade = item.result.grade
    return (
      <Badge tone={grade >= 3 ? 'bad' : grade >= 1 ? 'warn' : 'ok'}>
        Grade {grade} · {(item.result.confidence * 100).toFixed(0)}%
      </Badge>
    )
  }
  return (
    <Badge tone={item.result.flagged_total > 0 ? 'warn' : 'ok'}>
      {item.result.flagged_total} flagged / {item.result.total_beats}
    </Badge>
  )
}

function detail(item: MockScreening) {
  const result = item.result
  if (result.kind === 'dr') {
    return (
      <div className="history-detail">
        <img src={result.thumbnailDataUrl} alt={`Fundus thumbnail, grade ${result.grade}`} />
        <div>
          <h4>
            Grade {result.grade} — {drGradeLabel(result.grade)}
          </h4>
          <p className="muted small">
            Confidence {(result.confidence * 100).toFixed(1)}% · {result.model_version} ·{' '}
            {result.inference_ms} ms
          </p>
          <ul className="probs probs--compact">
            {[0, 1, 2, 3, 4].map((grade) => (
              <li
                key={grade}
                className={grade === result.grade ? 'probs__row probs__row--best' : 'probs__row'}
              >
                <span className="probs__label">
                  {grade} · {drGradeLabel(grade as 0)}
                </span>
                <span className="probs__bar">
                  <span style={{ width: `${((result.class_probs[grade] ?? 0) * 100).toFixed(1)}%` }} />
                </span>
                <span className="probs__value">{((result.class_probs[grade] ?? 0) * 100).toFixed(1)}%</span>
              </li>
            ))}
          </ul>
          <p className="muted small">Screening aid, not a medical diagnosis.</p>
        </div>
      </div>
    )
  }
  return (
    <div className="history-detail">
      <div>
        <h4>Beat distribution</h4>
        <ul className="counts">
          {(Object.keys(result.counts) as (keyof typeof result.counts)[]).map((label) => (
            <li key={label}>
              <Badge tone={label === 'N' ? 'muted' : 'warn'}>
                {label} · {BEAT_NAMES[label]}
              </Badge> {result.counts[label]}
            </li>
          ))}
        </ul>
        <p className="muted small">
          {result.duration_ms} ms @ {result.fs_hz} Hz · {result.model_version} ·{' '}
          {result.inference_ms} ms
        </p>
        <p className="muted small">Screening aid, not a medical diagnosis.</p>
      </div>
      {result.flagged.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Beat</th>
                <th>Class</th>
                <th>Time</th>
                <th>RR</th>
              </tr>
            </thead>
            <tbody>
              {result.flagged.map((beat) => (
                <tr key={`${beat.index}-${beat.start_ms}`}>
                  <td className="mono">{beat.index + 1}</td>
                  <td>
                    <Badge tone={beat.label === 'V' ? 'bad' : 'warn'}>{beat.label}</Badge>
                  </td>
                  <td className="mono">{(beat.start_ms / 1000).toFixed(2)} s</td>
                  <td className="mono">{beat.rr_ms ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
