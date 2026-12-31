import { create } from 'zustand'
import type { MockScreening } from '../types'

/**
 * Phase 3 placeholder for screening history.
 *
 * The API endpoint `GET /patients/{code}/screenings` already exists but
 * returns an empty page until the inference routes land (Phase 5). Until then
 * completed dummy screenings live in memory (mirrored to sessionStorage so a
 * refresh during a demo does not lose them).
 *
 * Phase 5: replace the local list with a `useEffect` that fetches from the API
 * and posts real results to `POST /screenings/dr|ecg`.
 */
const STORAGE_KEY = 'hs_mock_screenings'

function load(): MockScreening[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as MockScreening[]) : []
  } catch {
    return []
  }
}

interface ScreeningState {
  items: MockScreening[]
  add: (screening: MockScreening) => void
  remove: (id: string) => void
  clear: () => void
  /** Screenings recorded for one patient, newest first. */
  forPatient: (code: string) => MockScreening[]
}

function persist(items: MockScreening[]) {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(items.slice(0, 100)))
  } catch {
    /* quota/privacy mode — in-memory only is fine for a demo */
  }
}

export const useScreenings = create<ScreeningState>((set, get) => ({
  items: load(),

  add: (screening) => {
    const items = [screening, ...get().items]
    persist(items)
    set({ items })
  },

  remove: (id) => {
    const items = get().items.filter((item) => item.id !== id)
    persist(items)
    set({ items })
  },

  clear: () => {
    persist([])
    set({ items: [] })
  },

  forPatient: (code) =>
    get()
      .items.filter((item) => item.patient_code === code)
      .sort((a, b) => b.created_at.localeCompare(a.created_at)),
}))
