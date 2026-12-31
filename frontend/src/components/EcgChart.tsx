import { useMemo } from 'react'
import {
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { BEAT_NAMES } from '../lib/mockPredict'
import type { BeatLabel, ECGMockResult } from '../types'

const LABEL_COLORS: Record<BeatLabel, string> = {
  N: '#94a3b8',
  S: '#2563eb',
  V: '#dc2626',
  F: '#9333ea',
  Q: '#d97706',
}

interface TracePoint {
  t: number
  v: number
  flagged?: boolean
  label?: BeatLabel
}

interface MarkerPoint {
  t: number
  v: number
  label: BeatLabel
  index: number
  rr: number | null
  confidence: number
}

/**
 * ECG strip with flagged beats marked. The trace is downsampled for
 * performance; markers keep their true positions so they line up with the
 * waveform.
 */
export function EcgChart({ result }: { result: ECGMockResult }) {
  const { trace, markers, maxTime } = useMemo(() => {
    const stride = Math.max(1, Math.floor(result.samples.length / 3000))
    const points: TracePoint[] = []
    for (let i = 0; i < result.samples.length; i += stride) {
      const t = (i / result.fs_hz) * 1000
      points.push({ t, v: result.samples[i] })
    }

    // One marker per flagged beat, positioned on the trace.
    const marks: MarkerPoint[] = result.flagged.map((beat) => {
      const point = result.plot_points.find(
        (candidate) => Math.abs(candidate.t_ms - beat.start_ms) < 5,
      )
      return {
        t: beat.start_ms,
        v: point?.v ?? 0,
        label: beat.label,
        index: beat.index,
        rr: beat.rr_ms,
        confidence: beat.confidence,
      }
    })

    return {
      trace: points,
      markers: marks,
      maxTime: Math.max(result.duration_ms, points[points.length - 1]?.t ?? 0),
    }
  }, [result])

  if (trace.length === 0) {
    return <p className="muted">No samples to plot.</p>
  }

  return (
    <div className="ecg-chart">
      <ResponsiveContainer width="100%" height={300}>
        <ComposedChart data={trace} margin={{ top: 12, right: 16, left: -8, bottom: 0 }}>
          <XAxis
            type="number"
            dataKey="t"
            domain={[0, maxTime]}
            tickFormatter={(value: number) => `${(value / 1000).toFixed(0)}s`}
            tick={{ fontSize: 11 }}
            label={{ value: 'time (s)', position: 'insideBottomRight', fontSize: 11, dy: 8 }}
          />
          <YAxis
            domain={['auto', 'auto']}
            tickFormatter={(value: number) => Number(value).toFixed(1)}
            tick={{ fontSize: 11 }}
            label={{ value: 'mV', angle: -90, position: 'insideLeft', fontSize: 11 }}
          />
          <Tooltip
            cursor={{ strokeDasharray: '3 3' }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null
              const point = payload[0].payload as TracePoint
              return (
                <div className="tooltip">
                  <div>{(point.t / 1000).toFixed(2)} s · {point.v.toFixed(3)} mV</div>
                  {point.label && point.label !== 'N' && (
                    <div>
                      <strong>{BEAT_NAMES[point.label]}</strong> beat
                    </div>
                  )}
                </div>
              )
            }}
          />
          <ReferenceLine y={0} stroke="#cbd5e1" />
          <Line
            type="monotone"
            dataKey="v"
            stroke="#0f766e"
            strokeWidth={1.2}
            dot={false}
            isAnimationActive={false}
          />
          <Scatter
            data={markers}
            dataKey="v"
            shape={(props) => {
              const { payload, cx, cy } = props as {
                payload?: MarkerPoint
                cx?: number
                cy?: number
              }
              if (!payload || cx === undefined || cy === undefined) return null
              return (
                <g>
                  <circle
                    cx={cx}
                    cy={cy}
                    r={6}
                    fill={LABEL_COLORS[payload.label]}
                    fillOpacity={0.25}
                    stroke={LABEL_COLORS[payload.label]}
                    strokeWidth={1.5}
                  />
                  <circle cx={cx} cy={cy} r={2.5} fill={LABEL_COLORS[payload.label]} />
                </g>
              )
            }}
          />
        </ComposedChart>
      </ResponsiveContainer>

      <div className="ecg-legend">
        {(Object.keys(LABEL_COLORS) as BeatLabel[])
          .filter((label) => result.counts[label] > 0)
          .map((label) => (
            <span key={label} className="ecg-legend__item">
              <i style={{ background: LABEL_COLORS[label] }} aria-hidden="true" />
              <strong>{label}</strong> {BEAT_NAMES[label]} · {result.counts[label]}
            </span>
          ))}
      </div>
    </div>
  )
}
