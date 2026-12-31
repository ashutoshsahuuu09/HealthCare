import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { patientsApi } from '../api/endpoints'
import { DisclaimerBanner } from '../components/DisclaimerBanner'
import { EcgChart } from '../components/EcgChart'
import { FileDropzone } from '../components/FileDropzone'
import { PatientPicker } from '../components/PatientPicker'
import { Badge, ErrorStrip, Spinner } from '../components/Ui'
import { parseEcgText, runMockECG } from '../lib/mockPredict'
import { useAuth } from '../store/auth'
import { useScreenings } from '../store/screenings'
import type { ECGMockResult, Patient } from '../types'

export function ScreeningECGPage() {
  const [params] = useSearchParams()
  const user = useAuth((state) => state.user)
  const addScreening = useScreenings((state) => state.add)

  const [patient, setPatient] = useState<Patient | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ECGMockResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const parsedRef = useRef<number[] | null>(null)

  useEffect(() => {
    const code = params.get('patient')
    if (!code) return
    patientsApi
      .get(code)
      .then(setPatient)
      .catch((cause: unknown) => setError(errorMessage(cause)))
  }, [params])

  const run = async () => {
    if (!patient || !file) return
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      // Text formats are parsed for real; anything else falls back to the
      // synthetic strip so the demo always produces a chart.
      const isText = /\.(csv|tsv|txt)$/i.test(file.name)
      parsedRef.current = isText ? await parseEcgText(file) : null
      const prediction = await runMockECG(file, parsedRef.current ?? undefined)
      setResult(prediction)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const save = () => {
    if (!result || !patient || !file) return
    addScreening({
      id: `ecg-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      patient_code: patient.patient_id,
      patient_name: patient.full_name,
      type: 'ecg',
      status: 'completed',
      created_at: new Date().toISOString(),
      created_by: user?.id ?? 'unknown',
      filename: file.name,
      size_bytes: file.size,
      result,
    })
    setSaved('Screening saved to this session’s history.')
  }

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>ECG screening</h1>
          <p className="muted">
            Beat classification N/S/V/F/Q with flagged beats marked on the strip —{' '}
            <strong>dummy model</strong> for now.
          </p>
        </div>
      </header>

      <DisclaimerBanner />

      <div className="grid grid--2">
        <section className="card">
          <h2>1 · Patient</h2>
          <PatientPicker value={patient} onChange={setPatient} />

          <h2>2 · ECG signal file</h2>
          <FileDropzone
            kind="ecg"
            file={file}
            onFile={(next) => {
              setFile(next)
              setResult(null)
              setSaved(null)
              parsedRef.current = null
            }}
            busy={busy}
          />
          <p className="muted small">
            .csv/.tsv/.txt files are parsed for real (first numeric column); binary formats use a
            synthetic 10-second strip for this phase.
          </p>

          <h2>3 · Run</h2>
          <button
            type="button"
            className="btn btn--primary btn--block"
            disabled={!patient || !file || busy}
            onClick={() => void run()}
          >
            {busy ? 'Analysing…' : 'Analyse signal'}
          </button>
          {!patient && <p className="muted small">Select a patient first.</p>}
          {busy && <Spinner label="Segmenting beats and classifying…" />}
          {error && <ErrorStrip message={error} />}
          {saved && (
            <p className="saved" role="status">
              ✓ {saved} <Link className="linklike" to="/history">view history</Link>
            </p>
          )}
        </section>

        <section className="card card--wide">
          <h2>Result</h2>
          {!result ? (
            <div className="placeholder">
              <p className="muted">
                No analysis yet. The strip with flagged beats and the class breakdown appear here.
              </p>
            </div>
          ) : (
            <div className="result">
              <div className="result__head">
                <Badge tone={result.flagged_total > 0 ? 'warn' : 'ok'}>
                  {result.flagged_total} flagged / {result.total_beats} beats
                </Badge>
                <span className="muted small">
                  {result.duration_ms} ms @ {result.fs_hz} Hz ·{' '}
                  {(result.samples.length / result.fs_hz).toFixed(1)} s displayed
                </span>
              </div>

              <EcgChart result={result} />

              {result.flagged.length > 0 && (
                <>
                  <h3>Flagged beats</h3>
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>#</th>
                          <th>Class</th>
                          <th>Time</th>
                          <th>RR (ms)</th>
                          <th>Confidence</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.flagged.map((beat) => (
                          <tr key={`${beat.index}-${beat.start_ms}`}>
                            <td className="mono">{beat.index + 1}</td>
                            <td>
                              <Badge tone={beat.label === 'V' ? 'bad' : 'warn'}>
                                {beat.label}
                              </Badge>
                            </td>
                            <td className="mono">{(beat.start_ms / 1000).toFixed(2)} s</td>
                            <td className="mono">{beat.rr_ms ?? '—'}</td>
                            <td className="mono">{(beat.confidence * 100).toFixed(1)}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}

              <p className="muted small">
                {result.model_version} · {result.inference_ms} ms · generated{' '}
                {new Date().toLocaleTimeString()}
              </p>

              <div className="result__actions">
                <button type="button" className="btn btn--primary" onClick={save}>
                  Save screening
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setResult(null)
                    setSaved(null)
                  }}
                >
                  Clear result
                </button>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
