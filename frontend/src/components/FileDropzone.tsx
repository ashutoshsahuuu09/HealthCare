import { useCallback, useRef, useState, type DragEvent } from 'react'
import {
  DR_MAX_MB,
  ECG_MAX_MB,
  extensionOf,
  formatBytes,
  validateUpload,
  type UploadKind,
} from '../lib/validation'

interface Props {
  kind: UploadKind
  file: File | null
  onFile: (file: File | null) => void
  /** Set while a prediction is running. */
  busy?: boolean
}

const HINTS: Record<UploadKind, string> = {
  dr: `Fundus photograph — ${['png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff'].join(', ')} · max ${DR_MAX_MB} MB`,
  ecg: `ECG signal — csv / tsv / txt / npy / npz / dat · max ${ECG_MAX_MB} MB`,
}

/**
 * Drag-and-drop picker with the same four checks the API applies
 * (extension → size → content type → magic bytes) for instant feedback.
 */
export function FileDropzone({ kind, file, onFile, busy = false }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const accept = useCallback(
    async (candidate: File | null) => {
      if (!candidate) return
      const result = await validateUpload(kind, candidate)
      if (!result.ok) {
        setError(result.error)
        onFile(null)
        return
      }
      setError(null)
      onFile(candidate)
    },
    [kind, onFile],
  )

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setDragging(false)
    if (busy) return
    void accept(event.dataTransfer.files?.[0] ?? null)
  }

  return (
    <div className="dropzone">
      <div
        className={`dropzone__area${dragging ? ' dropzone__area--drag' : ''}${file ? ' dropzone__area--filled' : ''}`}
        role="button"
        tabIndex={0}
        aria-label="Choose a file"
        onClick={() => !busy && inputRef.current?.click()}
        onKeyDown={(event) => {
          if ((event.key === 'Enter' || event.key === ' ') && !busy) inputRef.current?.click()
        }}
        onDragOver={(event) => {
          event.preventDefault()
          if (!busy) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <span className="dropzone__icon" aria-hidden="true">
          {kind === 'dr' ? '🖼' : '〜'}
        </span>
        {file ? (
          <>
            <p className="dropzone__name">{file.name}</p>
            <p className="dropzone__meta">
              {formatBytes(file.size)} · {extensionOf(file.name) || 'no extension'} ·{' '}
              <button
                type="button"
                className="linklike"
                onClick={(event) => {
                  event.stopPropagation()
                  onFile(null)
                  setError(null)
                  if (inputRef.current) inputRef.current.value = ''
                }}
              >
                remove
              </button>
            </p>
          </>
        ) : (
          <>
            <p className="dropzone__title">Drop a file here, or click to browse</p>
            <p className="dropzone__hint">{HINTS[kind]}</p>
          </>
        )}
        <input
          ref={inputRef}
          type="file"
          className="visually-hidden"
          accept={kind === 'dr' ? '.png,.jpg,.jpeg,.webp,.tif,.tiff' : '.csv,.tsv,.txt,.npy,.npz,.dat'}
          onChange={(event) => void accept(event.target.files?.[0] ?? null)}
        />
      </div>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
