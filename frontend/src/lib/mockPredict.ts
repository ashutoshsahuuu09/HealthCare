/**
 * Phase 3 dummy prediction engine.
 *
 * Produces plausible-but-fake screening results so the whole product flow can
 * be built and demoed before the PyTorch models exist (Phase 4/5). Every
 * result is deterministic: the same file always yields the same numbers, so
 * screenshots, demos and tests are stable.
 *
 * The public surface (`runMockDR`, `runMockECG`) is intentionally shaped like
 * the real inference service — Phase 5 swaps the body, not the call sites.
 */

import type {
  BeatFlag,
  BeatLabel,
  DRGrade,
  DRMockResult,
  ECGMockResult,
} from '../types'

export const MOCK_MODEL_DR = 'dummy-efficientnet-b4@0.3.0'
export const MOCK_MODEL_ECG = 'dummy-cnn-beats@0.3.0'

const DR_LABELS = ['No DR', 'Mild', 'Moderate', 'Severe', 'Proliferative DR']

/** FNV-1a 32-bit — small, fast, and stable across runs/browsers. */
function hashBytes(bytes: Uint8Array): number {
  let hash = 0x811c9dc5
  for (let i = 0; i < bytes.length; i++) {
    hash ^= bytes[i]
    hash = Math.imul(hash, 0x01000193)
  }
  return hash >>> 0
}

/** Deterministic PRNG so "random" outputs are reproducible per file. */
function mulberry32(seed: number): () => number {
  let state = seed
  return () => {
    state = (state + 0x6d2b79f5) | 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, value))
}

// ---------------------------------------------------------------------------
// Diabetic retinopathy (dummy)
// ---------------------------------------------------------------------------

/** Read a downsampled greyscale copy of the image for feature extraction. */
async function imageFeatures(file: File): Promise<{ hash: number; mean: number }> {
  const bitmap = await createImageBitmap(file)
  const size = 64
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    bitmap.close()
    return { hash: hashBytes(new Uint8Array(0)), mean: 0.5 }
  }
  ctx.drawImage(bitmap, 0, 0, size, size)
  bitmap.close()
  const { data } = ctx.getImageData(0, 0, size, size)

  let sum = 0
  const grey = new Uint8Array(size * size)
  for (let i = 0; i < grey.length; i++) {
    const offset = i * 4
    // Perceptual luminance — the fundus background dominates this value.
    const value = Math.round(0.299 * data[offset] + 0.587 * data[offset + 1] + 0.114 * data[offset + 2])
    grey[i] = value
    sum += value
  }
  // Hash the pixels too, so colour/detail differences change the outcome.
  return { hash: hashBytes(grey), mean: sum / (grey.length * 255) }
}

/** Build a synthetic Grad-CAM-style overlay (turbo-ish ramp, alpha-blended). */
function buildOverlay(file: File, grade: DRGrade): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Could not read the selected image.'))
    reader.onload = () => {
      const source = String(reader.result)
      const image = new Image()
      image.onerror = () => reject(new Error('Could not decode the selected image.'))
      image.onload = () => {
        const canvas = document.createElement('canvas')
        canvas.width = image.naturalWidth
        canvas.height = image.naturalHeight
        const ctx = canvas.getContext('2d')
        if (!ctx) {
          reject(new Error('Canvas is unavailable in this browser.'))
          return
        }
        ctx.drawImage(image, 0, 0)

        // Heat blobs: more numerous and hotter as the grade rises.
        const blobCount = 3 + grade * 2
        const rand = mulberry32(0xc0ffee ^ grade)
        for (let i = 0; i < blobCount; i++) {
          const cx = rand() * canvas.width
          const cy = rand() * canvas.height
          const radius = (0.06 + rand() * 0.16) * Math.min(canvas.width, canvas.height)
          const hot = 0.35 + rand() * 0.55
          const gradient = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius)
          // Turbo-like ramp: blue → teal → yellow → red.
          gradient.addColorStop(0, `rgba(255, 45, 30, ${hot})`)
          gradient.addColorStop(0.4, `rgba(255, 190, 0, ${hot * 0.75})`)
          gradient.addColorStop(0.7, `rgba(0, 200, 190, ${hot * 0.45})`)
          gradient.addColorStop(1, 'rgba(30, 40, 255, 0)')
          ctx.fillStyle = gradient
          ctx.beginPath()
          ctx.arc(cx, cy, radius, 0, Math.PI * 2)
          ctx.fill()
        }
        resolve(canvas.toDataURL('image/jpeg', 0.82))
      }
      image.src = source
    }
    reader.readAsDataURL(file)
  })
}

function buildThumbnail(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Could not read the selected image.'))
    reader.onload = () => {
      const image = new Image()
      image.onerror = () => reject(new Error('Could not decode the selected image.'))
      image.onload = () => {
        const canvas = document.createElement('canvas')
        const scale = 240 / Math.max(image.naturalWidth, image.naturalHeight)
        canvas.width = Math.max(1, Math.round(image.naturalWidth * scale))
        canvas.height = Math.max(1, Math.round(image.naturalHeight * scale))
        const ctx = canvas.getContext('2d')
        if (!ctx) {
          reject(new Error('Canvas is unavailable in this browser.'))
          return
        }
        ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
        resolve(canvas.toDataURL('image/jpeg', 0.7))
      }
      image.src = String(reader.result)
    }
    reader.readAsDataURL(file)
  })
}

/** Softmax over a logit array. */
function softmax(logits: number[]): number[] {
  const max = Math.max(...logits)
  const exps = logits.map((logit) => Math.exp(logit - max))
  const total = exps.reduce((acc, value) => acc + value, 0)
  return exps.map((value) => value / total)
}

/**
 * Generate a dummy DR result for an uploaded fundus image.
 * Grade is derived from the image content so different photos differ.
 */
export async function runMockDR(file: File): Promise<DRMockResult> {
  const started = performance.now()
  const { hash, mean } = await imageFeatures(file)

  // Brighter images (well-lit fundus) skew toward lower grades; the hash adds
  // per-image variety so the demo never looks hardcoded.
  const gradeSeed = (hash % 100) / 100
  const grade = clamp(
    Math.round(gradeSeed * 4 * (0.6 + (1 - mean) * 0.8)),
    0,
    4,
  ) as DRGrade

  const rand = mulberry32(hash)
  const logits = [0, 0, 0, 0, 0].map((_, index) => {
    const distance = Math.abs(index - grade)
    return 2.4 - distance * 1.9 + (rand() - 0.5) * 0.7
  })
  const classProbs = softmax(logits)
  const confidence = clamp(classProbs[grade] + (rand() - 0.5) * 0.06, 0.42, 0.97)

  const [overlayDataUrl, thumbnailDataUrl] = await Promise.all([
    buildOverlay(file, grade),
    buildThumbnail(file),
  ])

  return {
    kind: 'dr',
    grade,
    confidence,
    class_probs: classProbs,
    overlayDataUrl,
    thumbnailDataUrl,
    model_version: MOCK_MODEL_DR,
    inference_ms: Math.round(performance.now() - started),
  }
}

export function drGradeLabel(grade: DRGrade): string {
  return DR_LABELS[grade]
}

// ---------------------------------------------------------------------------
// ECG arrhythmia (dummy)
// ---------------------------------------------------------------------------

/** Parse an uploaded ECG text file (csv/tsv/txt) into mV samples. */
export async function parseEcgText(file: File): Promise<number[]> {
  const text = await file.text()
  const lines = text.split(/\r?\n/)
  const samples: number[] = []
  for (const line of lines) {
    if (!line.trim() || /^[a-z#]/i.test(line.trim())) continue // header/comment
    const token = line.split(/[,;\t ]+/).filter(Boolean)
    // Take the first numeric column (lead I / MLII style files).
    for (const candidate of token) {
      const value = Number(candidate)
      if (Number.isFinite(value)) {
        samples.push(value)
        break
      }
    }
    if (samples.length >= 50_000) break // enough for a demo trace
  }
  return samples
}

/** A plausible synthetic ECG trace when no samples could be parsed. */
function syntheticTrace(rand: () => number, beats: number, fs: number): number[] {
  const samples: number[] = []
  const beatLength = Math.round(fs * 0.86)
  for (let beat = 0; beat < beats; beat++) {
    const amplitude = 0.9 + rand() * 0.5
    for (let i = 0; i < beatLength; i++) {
      const phase = i / beatLength
      // Rough P-QRS-T morphology in mV.
      let value = 0
      value += 0.12 * Math.exp(-((phase - 0.18) ** 2) / 0.0018) // P
      value -= 0.08 * Math.exp(-((phase - 0.3) ** 2) / 0.0004) // Q
      value += 1.15 * amplitude * Math.exp(-((phase - 0.34) ** 2) / 0.0006) // R
      value -= 0.28 * amplitude * Math.exp(-((phase - 0.39) ** 2) / 0.0009) // S
      value += 0.22 * Math.exp(-((phase - 0.6) ** 2) / 0.006) // T
      value += (rand() - 0.5) * 0.035 // baseline noise
      samples.push(value)
    }
  }
  return samples
}

function labelBeat(rrMs: number, rand: () => number, fs: number): BeatLabel {
  // Simplified rhythm logic: tachy/brady-ish RR windows stand in for the
  // AAMI classes (N normal, S supraventricular, V ventricular, F fusion,
  // Q unclassifiable).
  if (rrMs < 450) return 'V'
  if (rrMs < 520) return rand() < 0.6 ? 'S' : 'N'
  if (rrMs > 1250) return rand() < 0.5 ? 'Q' : 'N'
  if (rrMs > 1050 && rand() < 0.3) return 'S'
  void fs
  return 'N'
}

/**
 * Generate a dummy ECG result: beat detection + classification placeholders,
 * flagged beats highlighted for the chart.
 */
export async function runMockECG(file: File, parsed?: number[]): Promise<ECGMockResult> {
  const started = performance.now()
  const fs = 360 // MIT-BIH sampling rate
  const rand = mulberry32(hashBytes(new Uint8Array(0)) ^ file.size)

  let samples = parsed && parsed.length >= 100 ? parsed : []
  if (samples.length < 100) {
    // Fall back to a synthetic 10-second strip so the demo always works.
    samples = syntheticTrace(rand, 12, fs)
  }

  // --- crude Pan-Tompkins style detection on the RR intervals -------------
  const beatLength = Math.round(fs * 0.86)
  const totalBeats = Math.max(1, Math.floor(samples.length / beatLength))
  const counts: Record<BeatLabel, number> = { N: 0, S: 0, V: 0, F: 0, Q: 0 }
  const flagged: BeatFlag[] = []
  const plotPoints: ECGMockResult['plot_points'] = []
  let previousOnset = 0

  for (let beat = 0; beat < totalBeats; beat++) {
    const onset = beat * beatLength
    const rrMs = beat === 0 ? null : ((onset - previousOnset) / fs) * 1000
    previousOnset = onset
    const label = rrMs === null ? 'N' : labelBeat(rrMs, rand, fs)
    counts[label] += 1

    const isFlagged = label !== 'N'
    if (isFlagged) {
      // Confidence faked from the RR deviation — deterministic per file.
      const deviation = rrMs === null ? 0 : Math.abs(rrMs - 850) / 850
      flagged.push({
        index: beat,
        label,
        start_ms: Math.round((onset / fs) * 1000),
        rr_ms: rrMs === null ? null : Math.round(rrMs),
        confidence: clamp(0.62 + deviation * 0.35, 0.5, 0.98),
      })
    }
    plotPoints.push({
      t_ms: Math.round((onset / fs) * 1000),
      v: 0, // position on the strip, filled below from the actual sample
      label,
    })
  }

  // Resolve marker heights from the real trace at each beat onset.
  for (const point of plotPoints) {
    const index = Math.min(samples.length - 1, Math.round((point.t_ms / 1000) * fs))
    point.v = samples[index] ?? 0
  }

  // Downsample to ~2000 points for a responsive chart.
  const stride = Math.max(1, Math.floor(samples.length / 2000))
  const display: number[] = []
  for (let i = 0; i < samples.length; i += stride) {
    display.push(Number(samples[i].toFixed(4)))
  }

  return {
    kind: 'ecg',
    fs_hz: fs,
    duration_ms: Math.round((samples.length / fs) * 1000),
    samples: display,
    counts,
    total_beats: totalBeats,
    flagged,
    flagged_total: flagged.length,
    plot_points: plotPoints,
    model_version: MOCK_MODEL_ECG,
    inference_ms: Math.round(performance.now() - started),
  }
}

/** Long-form beat name for labels/tooltips. */
export const BEAT_NAMES: Record<BeatLabel, string> = {
  N: 'Normal',
  S: 'Supraventricular',
  V: 'Ventricular',
  F: 'Fusion',
  Q: 'Unknown',
}
