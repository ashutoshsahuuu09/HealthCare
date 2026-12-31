import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { patientsApi } from '../api/endpoints'
import { DisclaimerBanner } from '../components/DisclaimerBanner'
import { FileDropzone } from '../components/FileDropzone'
import { PatientPicker } from '../components/PatientPicker'
import { Badge, ErrorStrip, Spinner } from '../components/Ui'
import { drGradeLabel, runMockDR } from '../lib/mockPredict'
import { useAuth } from '../store/auth'
import { useScreenings } from '../store/screenings'
import type { DRMockResult, Patient } from '../types'

export function ScreeningDRPage() {
  const [params] = useSearchParams()
  const user = useAuth((state) => state.user)
  const addScreening = useScreenings((state) => state.add)

  const [patient, setPatient] = useState<Patient | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<DRMockResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [showOriginal, setShowOriginal] = useState(false)
  const [originalUrl, setOriginalUrl] = useState<string | null>(null)

  // Allow /screening/dr?patient=PAT-XXXX to preselect the record.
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
      const prediction = await runMockDR(file)
      setResult(prediction)
      setOriginalUrl(URL.createObjectURL(file))
      setShowOriginal(false)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const save = () => {
    if (!result || !patient || !file) return
    addScreening({
      id: `dr-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      patient_code: patient.patient_id,
      patient_name: patient.full_name,
      type: 'dr',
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
          <h1>Retina screening</h1>
          <p className="muted">
            Diabetic retinopathy grading 0–4 with a Grad-CAM explanation — <strong>dummy model</strong> for now.
          </p>
        </div>
      </header>

      <DisclaimerBanner />

      <div className="grid grid--2">
        <section className="card">
          <h2>1 · Patient</h2>
          <PatientPicker value={patient} onChange={setPatient} />

          <h2>2 · Fundus image</h2>
          <FileDropzone kind="dr" file={file} onFile={(next) => { setFile(next); setResult(null); setSaved(null) }} busy={busy} />

          <h2>3 · Run</h2>
          <button
            type="button"
            className="btn btn--primary btn--block"
            disabled={!patient || !file || busy}
            onClick={() => void run()}
          >
            {busy ? 'Analysing…' : 'Analyse image'}
          </button>
          {!patient && <p className="muted small">Select a patient first.</p>}
          {busy && <Spinner label="Running dummy inference…" />}
          {error && <ErrorStrip message={error} />}
          {saved && (
            <p className="saved" role="status">
              ✓ {saved} <Link className="linklike" to="/history">view history</Link>
            </p>
          )}
        </section>

        <section className="card">
          <h2>Result</h2>
          {!result ? (
            <div className="placeholder">
              <p className="muted">
                No analysis yet. The result — grade, confidence and heatmap — appears here.
              </p>
            </div>
          ) : (
            <div className="result">
              <div className="result__head">
                <Badge tone={result.grade >= 3 ? 'bad' : result.grade >= 1 ? 'warn' : 'ok'}>
                  Grade {result.grade} · {drGradeLabel(result.grade)}
                </Badge>
                <span className="result__confidence">
                  {(result.confidence * 100).toFixed(1)}% confidence
                </span>
              </div>

              <div className="result__image">
                <img
                  src={showOriginal ? (originalUrl ?? result.overlayDataUrl) : result.overlayDataUrl}
                  alt={
                    showOriginal
                      ? 'Original fundus photograph'
                      : `Fundus photograph with dummy Grad-CAM overlay, grade ${result.grade}`
                  }
                />
                <button
                  type="button"
                  className="btn btn--small result__toggle"
                  onClick={() => setShowOriginal((value) => !value)}
                >
                  {showOriginal ? 'Show heatmap' : 'Show original'}
                </button>
              </div>

              <h3>Class probabilities</h3>
              <ul className="probs">
                {[0, 1, 2, 3, 4].map((grade) => {
                  const probability = result.class_probs[grade] ?? 0
                  return (
                    <li key={grade} className={grade === result.grade ? 'probs__row probs__row--best' : 'probs__row'}>
                      <span className="probs__label">
                        {grade} · {drGradeLabel(grade as 0)}
                      </span>
                      <span className="probs__bar">
                        <span style={{ width: `${(probability * 100).toFixed(1)}%` }} />
                      </span>
                      <span className="probs__value">{(probability * 100).toFixed(1)}%</span>
                    </li>
                  )
                })}
              </ul>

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
