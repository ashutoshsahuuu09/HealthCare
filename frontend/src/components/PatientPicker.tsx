import { useEffect, useMemo, useRef, useState } from 'react'
import { patientsApi } from '../api/endpoints'
import type { Patient } from '../types'
import { errorMessage } from '../api/client'

interface Props {
  value: Patient | null
  onChange: (patient: Patient | null) => void
}

/**
 * Type-to-search patient picker (debounced). Screenings must be attached to a
 * patient record, so both screening pages start here.
 */
export function PatientPicker({ value, onChange }: Props) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Patient[]>([])
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState(false)
  const [highlight, setHighlight] = useState(0)
  const abortRef = useRef(0)

  useEffect(() => {
    if (!open) return
    const token = ++abortRef.current
    const timer = setTimeout(() => {
      patientsApi
        .list({ q: query.trim() || undefined, size: 8, is_active: true })
        .then((page) => {
          if (abortRef.current !== token) return
          setResults(page.items)
          setError(null)
          setHighlight(0)
        })
        .catch((cause: unknown) => {
          if (abortRef.current !== token) return
          setError(errorMessage(cause))
        })
    }, 250)
    return () => clearTimeout(timer)
  }, [query, open])

  const label = useMemo(() => {
    if (value) return `${value.patient_id} · ${value.full_name}`
    return ''
  }, [value])

  if (value) {
    return (
      <div className="picker picker--selected">
        <div>
          <strong>{value.full_name}</strong>
          <span className="muted"> {value.patient_id}</span>
          <div className="muted small">
            {value.sex} · born {value.date_of_birth}
          </div>
        </div>
        <button type="button" className="btn btn--small" onClick={() => onChange(null)}>
          Change
        </button>
      </div>
    )
  }

  return (
    <div className="picker">
      <input
        className="input"
        placeholder="Search patient by name or code (e.g. PAT-DEMO001)…"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (!results.length) return
          if (event.key === 'ArrowDown') {
            event.preventDefault()
            setHighlight((index) => Math.min(results.length - 1, index + 1))
          } else if (event.key === 'ArrowUp') {
            event.preventDefault()
            setHighlight((index) => Math.max(0, index - 1))
          } else if (event.key === 'Enter') {
            event.preventDefault()
            onChange(results[highlight])
            setOpen(false)
          } else if (event.key === 'Escape') {
            setOpen(false)
          }
        }}
      />
      {open && (
        <ul className="picker__list" role="listbox">
          {error && <li className="picker__empty">{error}</li>}
          {!error && results.length === 0 && (
            <li className="picker__empty">No matching patients.</li>
          )}
          {results.map((patient, index) => (
            <li key={patient.id}>
              <button
                type="button"
                role="option"
                aria-selected={index === highlight}
                className={`picker__option${index === highlight ? ' picker__option--active' : ''}`}
                onMouseEnter={() => setHighlight(index)}
                onClick={() => {
                  onChange(patient)
                  setOpen(false)
                }}
              >
                <strong>{patient.full_name}</strong>
                <span className="muted"> {patient.patient_id}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <input type="hidden" value={label} readOnly />
    </div>
  )
}
