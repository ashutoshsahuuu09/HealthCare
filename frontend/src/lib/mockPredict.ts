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

/** A plausible synthetic P-QRS-T morphology (mV) for one beat. */
function beatWaveform(rand: () => number, fs: number, wide: boolean): number[] {
  const length = Math.round(fs * 0.9)
  const amplitude = 0.9 + rand() * 0.5
  const qrsWidth = wide ? 0.0045 : 0.0006 // a wide QRS marks ventricular ectopy
  const out: number[] = []
  for (let i = 0; i < length; i++) {
    const phase = i / length
    // Rough P-QRS-T morphology in mV.
    let value = 0
    value += 0.12 * Math.exp(-((phase - 0.18) ** 2) / 0.0018) // P
    value -= 0.08 * Math.exp(-((phase - 0.3) ** 2) / 0.0004) // Q
    value += (wide ? 0.9 : 1.15) * amplitude * Math.exp(-((phase - 0.34) ** 2) / qrsWidth) // R
    value -= 0.28 * amplitude * Math.exp(-((phase - 0.39) ** 2) / 0.0009) // S
    value += 0.22 * Math.exp(-((phase - 0.6) ** 2) / 0.006) // T
    value += (rand() - 0.5) * 0.035 // baseline noise
    out.push(value)
  }
  return out
}

/**
 * Plan beat positions with realistic RR variability (680–960 ms) plus
 * occasional ectopy: shortcouplets (420 ms → ventricular) and long pauses
 * (1350 ms → unclassifiable), so the demo strip is never a metronome.
 */
function planBeats(rand: () => number, fs: number): { onsets: number[]; labels: BeatLabel[] } {
  const onsets: number[] = []
  const labels: BeatLabel[] = []
  let cursor = 0
  let previous: number | null = null
  while (onsets.length < 40) {
    onsets.push(cursor)
    const roll = rand()
    const seconds = roll < 0.06 ? 0.42 : roll < 0.12 ? 1.35 : 0.68 + rand() * 0.28
    if (previous !== null) {
      labels.push(labelBeat(((cursor - previous) / fs) * 1000, rand))
    }
    previous = cursor
    cursor += Math.round(seconds * fs)
  }
  labels.push('N') // the first beat has no RR history
  return { onsets, labels }
}

/**
 * R-peak detector: remove the slow baseline with a moving average, then pick
 * local maxima of the residual above an adaptive threshold (a simplified
 * Pan-Tompkins pass — plenty for a demo, and it works on real MIT-BIH strips).
 */
function detectPeaks(samples: number[], fs: number): number[] {
  const window = Math.max(1, Math.round(fs * 0.12))
  const energy: number[] = []
  const queue: number[] = []
  let running = 0
  for (let i = 0; i < samples.length; i++) {
    queue.push(samples[i])
    running += samples[i]
    if (queue.length > window) running -= queue.shift() ?? 0
    energy.push(Math.abs(samples[i] - running / queue.length))
  }

  const sorted = [...energy].sort((a, b) => a - b)
  const p98 = sorted[Math.floor(sorted.length * 0.98)] ?? 0
  const mean = energy.reduce((acc, value) => acc + value, 0) / Math.max(1, energy.length)
  const threshold = Math.max(mean * 3.5, p98 * 0.55)
  const minGap = Math.round(fs * 0.25) // refractory period

  const peaks: number[] = []
  let last = -minGap
  for (let i = 1; i < energy.length - 1; i++) {
    if (
      energy[i] >= threshold &&
      energy[i] >= energy[i - 1] &&
      energy[i] > energy[i + 1] &&
      i - last >= minGap
    ) {
      peaks.push(i)
      last = i
    }
  }
  return peaks
}

/** Last-resort fixed grid when the detector finds nothing usable. */
function gridPeaks(samples: number[], fs: number): number[] {
  const step = Math.round(fs * 0.86)
  const peaks: number[] = []
  for (let i = Math.round(fs * 0.34); i < samples.length; i += step) peaks.push(i)
  return peaks
}

function labelBeat(rrMs: number | null, rand: () => number): BeatLabel {
  // Simplified rhythm logic: RR windows stand in for the AAMI classes
  // (N normal, S supraventricular, V ventricular, F fusion, Q unclassifiable).
  if (rrMs === null) return 'N'
  if (rrMs < 450) return 'V'
  if (rrMs < 520) return rand() < 0.6 ? 'S' : 'N'
  if (rrMs > 1250) return rand() < 0.5 ? 'Q' : 'N'
  if (rrMs > 1050 && rand() < 0.3) return 'S'
  return 'N'
}

/**
 * Generate a dummy ECG result: real peak detection when the upload is a
 * parseable signal, otherwise a synthetic strip — then beat classification
 * placeholders with flagged beats marked for the chart.
 */
export async function runMockECG(file: File, parsed?: number[]): Promise<ECGMockResult> {
  const started = performance.now()
  const fs = 360 // MIT-BIH sampling rate
  const rand = mulberry32(0x5eed ^ file.size ^ file.name.length)

  let samples: number[]
  let peaks: number[]

  if (parsed && parsed.length >= 1000) {
    // Real signal: detect the beats from the data itself.
    samples = parsed
    peaks = detectPeaks(samples, fs)
    if (peaks.length < 3) peaks = gridPeaks(samples, fs)
  } else {
    // No usable signal: synthesise a strip whose beat positions we know.
    const plan = planBeats(rand, fs)
    peaks = plan.onsets.map((onset) => onset + Math.round(0.34 * fs))
    const total = plan.onsets[plan.onsets.length - 1] + Math.round(fs * 0.9)
    samples = new Array<number>(total).fill(0)
    plan.onsets.forEach((onset, index) => {
      const wave = beatWaveform(rand, fs, plan.labels[index] === 'V')
      for (let j = 0; j < wave.length && onset + j < total; j++) {
        samples[onset + j] += wave[j]
      }
    })
  }

  peaks = peaks.slice(0, 600)

  const counts: Record<BeatLabel, number> = { N: 0, S: 0, V: 0, F: 0, Q: 0 }
  const flagged: BeatFlag[] = []
  const plotPoints: ECGMockResult['plot_points'] = []

  for (let index = 0; index < peaks.length; index++) {
    const onset = peaks[index]
    const next = peaks[index + 1]
    const rrMs = next === undefined ? null : ((next - onset) / fs) * 1000
    const label = labelBeat(rrMs, rand)
    counts[label] += 1

    const tMs = Math.round((onset / fs) * 1000)
    plotPoints.push({ t_ms: tMs, v: samples[onset] ?? 0, label })

    if (label !== 'N') {
      // Confidence faked from the RR deviation — deterministic per file.
      const deviation = rrMs === null ? 0 : Math.abs(rrMs - 830) / 830
      flagged.push({
        index,
        label,
        start_ms: tMs,
        rr_ms: rrMs === null ? null : Math.round(rrMs),
        confidence: clamp(0.62 + deviation * 0.35, 0.5, 0.98),
      })
    }
  }

  // Downsample for the chart, keeping both extremes of every bucket so the
  // QRS spikes survive (plain stride sampling would clip them away).
  const bucket = Math.max(1, Math.floor(samples.length / 1500))
  const display: number[] = []
  for (let start = 0; start < samples.length; start += bucket) {
    let low = Infinity
    let high = -Infinity
    const end = Math.min(start + bucket, samples.length)
    for (let i = start; i < end; i++) {
      const value = samples[i]
      if (value < low) low = value
      if (value > high) high = value
    }
    display.push(Number(low.toFixed(4)), Number(high.toFixed(4)))
  }

  return {
    kind: 'ecg',
    fs_hz: fs,
    duration_ms: Math.round((samples.length / fs) * 1000),
    samples: display,
    counts,
    total_beats: peaks.length,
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
