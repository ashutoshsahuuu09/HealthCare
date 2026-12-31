/**
 * Types mirroring the FastAPI schemas (backend/app/api/schemas.py).
 *
 * Anything marked `mock*` / `Mock*` is Phase 3 dummy data: the real model
 * inference endpoints arrive in Phase 5 and will replace the mock service
 * without changing these shapes.
 */

// --------------------------------------------------------------------------- #
// auth / users
// --------------------------------------------------------------------------- #
export type Role = 'admin' | 'health_worker'

export interface User {
  id: string
  email: string
  full_name: string
  role: Role
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface UserCreate {
  email: string
  password: string
  full_name: string
  role: Role
  is_active?: boolean
}

export interface UserUpdate {
  full_name?: string
  password?: string
  role?: Role
  is_active?: boolean
}

// --------------------------------------------------------------------------- #
// patients
// --------------------------------------------------------------------------- #
export type Sex = 'male' | 'female' | 'other' | 'unknown'

export interface Patient {
  id: string
  patient_id: string
  full_name: string
  date_of_birth: string
  sex: Sex
  phone: string | null
  notes: string | null
  is_active: boolean
  created_by: string
  created_at: string
  updated_at: string
}

export interface PatientCreate {
  patient_id?: string | null
  full_name: string
  date_of_birth: string
  sex: Sex
  phone?: string | null
  notes?: string | null
}

export type PatientUpdate = Partial<PatientCreate> & { is_active?: boolean }

export interface PatientQuery {
  q?: string
  sex?: Sex
  is_active?: boolean
  page?: number
  size?: number
}

// --------------------------------------------------------------------------- #
// shared envelopes
// --------------------------------------------------------------------------- #
export interface Page<T> {
  items: T[]
  total: number
  page: number
  size: number
  pages: number
}

export interface ScreeningSummary {
  id: string
  type: 'dr' | 'ecg'
  status: 'pending' | 'processing' | 'completed' | 'failed'
  report_file_id: string | null
  created_by: string
  created_at: string
  updated_at: string
}

// --------------------------------------------------------------------------- #
// mock screening results (Phase 3 dummy predictions)
// --------------------------------------------------------------------------- #
export type BeatLabel = 'N' | 'S' | 'V' | 'F' | 'Q'
export type DRGrade = 0 | 1 | 2 | 3 | 4

export interface DRMockResult {
  kind: 'dr'
  grade: DRGrade
  confidence: number
  class_probs: number[]
  /** Composite image + heatmap overlay, ready to render in an <img>. */
  overlayDataUrl: string
  /** Small copy kept in the screening record for history/thumbnails. */
  thumbnailDataUrl: string
  model_version: string
  inference_ms: number
}

export interface BeatFlag {
  index: number
  label: BeatLabel
  start_ms: number
  rr_ms: number | null
  confidence: number
}

export interface ECGPlotPoint {
  t_ms: number
  v: number
  label: BeatLabel
}

export interface ECGMockResult {
  kind: 'ecg'
  fs_hz: number
  duration_ms: number
  /** Downsampled trace for the chart (values in mV). */
  samples: number[]
  counts: Record<BeatLabel, number>
  total_beats: number
  flagged: BeatFlag[]
  flagged_total: number
  /** Marker positions of the flagged beats on the chart. */
  plot_points: ECGPlotPoint[]
  model_version: string
  inference_ms: number
}

export type MockResult = DRMockResult | ECGMockResult

export interface MockScreening {
  id: string
  patient_code: string
  patient_name: string
  type: 'dr' | 'ecg'
  status: 'completed'
  created_at: string
  created_by: string
  filename: string
  size_bytes: number
  result: MockResult
}
