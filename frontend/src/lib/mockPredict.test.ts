import { describe, expect, it, vi } from 'vitest'
import { parseEcgText, runMockECG, BEAT_NAMES } from './mockPredict'

function csvFile(rows: number, name = 'strip.csv'): File {
  const lines = ['time,lead']
  for (let i = 0; i < rows; i++) {
    lines.push(`${(i / 360).toFixed(4)},${(Math.sin(i / 20) * 0.3).toFixed(4)}`)
  }
  return new File([lines.join('\n')], name, { type: 'text/csv' })
}

/** A clean synthetic signal: quiet baseline with a sharp R spike every 300 samples. */
function spikySignal(seconds: number, fs = 360): number[] {
  const samples: number[] = []
  for (let i = 0; i < seconds * fs; i++) {
    let value = 0.05 * Math.sin(i / 40)
    for (const offset of [-2, -1, 0, 1, 2]) {
      if (((i + offset) % 300) === 0) value += offset === 0 ? 1.4 : 0.5
    }
    samples.push(value)
  }
  return samples
}

describe('parseEcgText', () => {
  it('reads the first numeric column of every row', async () => {
    const samples = await parseEcgText(csvFile(500))
    expect(samples).toHaveLength(500)
    expect(samples[0]).toBeCloseTo(0, 4)
  })

  it('skips header lines', async () => {
    const file = new File(['v\n1.0\n2.5\n'], 'x.txt', { type: 'text/plain' })
    const samples = await parseEcgText(file)
    expect(samples).toEqual([1, 2.5])
  })
})

describe('runMockECG (dummy model)', () => {
  it('produces a synthetic strip with counts that add up', async () => {
    const result = await runMockECG(new File(['x'], 'signal.npz'))

    expect(result.kind).toBe('ecg')
    expect(result.total_beats).toBeGreaterThan(10)
    const total = Object.values(result.counts).reduce((sum, count) => sum + count, 0)
    expect(total).toBe(result.total_beats)
    expect(result.plot_points).toHaveLength(result.total_beats)
    expect(result.duration_ms).toBeGreaterThan(0)
    expect(result.samples.length).toBeGreaterThan(500)
  })

  it('flags some beats as abnormal (the demo would be useless otherwise)', async () => {
    const result = await runMockECG(new File(['x'], 'signal.npz'))
    expect(result.flagged_total).toBeGreaterThan(0)
    expect(result.flagged_total).toBe(result.total_beats - result.counts.N)
    expect(result.flagged.every((beat) => beat.label !== 'N')).toBe(true)
    expect(result.flagged.every((beat) => beat.confidence >= 0.5)).toBe(true)
    // every beat class is one of the AAMI labels
    expect(Object.keys(result.counts).sort()).toEqual(['F', 'N', 'Q', 'S', 'V'])
    for (const label of result.flagged) {
      expect(BEAT_NAMES[label.label]).toBeTruthy()
    }
  })

  it('is deterministic for the same file', async () => {
    const file = new File(['x'], 'signal.npz')
    const first = await runMockECG(file)
    const second = await runMockECG(file)
    const { inference_ms: _a, ...a } = first
    const { inference_ms: _b, ...b } = second
    expect(a).toEqual(b)
  })

  it('detects real beats in a provided signal', async () => {
    const signal = spikySignal(10)
    const file = new File(['x'], 'strip.csv', { type: 'text/csv' })
    const result = await runMockECG(file, signal)

    // spikes every 300 samples @360 Hz ≈ 0.83 s → ~12 beats in 10 s
    expect(result.total_beats).toBeGreaterThanOrEqual(9)
    expect(result.total_beats).toBeLessThanOrEqual(14)
    expect(result.duration_ms).toBeCloseTo((10 * 1000), -2)
    // markers must sit on the trace, not at zero
    expect(result.plot_points.some((point) => Math.abs(point.v) > 0.5)).toBe(true)
  })

  it('ignores a signal that is too short to be real', async () => {
    const result = await runMockECG(new File(['x'], 'strip.csv'), [0.1, 0.2, 0.3])
    expect(result.total_beats).toBeGreaterThan(10) // synthetic fallback
  })
})
