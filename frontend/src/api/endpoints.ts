import { api } from './client'
import type {
  Page,
  Patient,
  PatientCreate,
  PatientQuery,
  PatientUpdate,
  ScreeningSummary,
  TokenResponse,
  User,
  UserCreate,
  UserUpdate,
} from '../types'

// --------------------------------------------------------------------------- #
// auth
// --------------------------------------------------------------------------- #
export const authApi = {
  login: async (email: string, password: string): Promise<TokenResponse> => {
    const { data } = await api.post<TokenResponse>('/auth/login', { email, password })
    return data
  },
  me: async (): Promise<User> => {
    const { data } = await api.get<User>('/auth/me')
    return data
  },
}

// --------------------------------------------------------------------------- #
// patients
// --------------------------------------------------------------------------- #
function patientParams(query: PatientQuery): Record<string, string | number | boolean> {
  const params: Record<string, string | number | boolean> = {}
  if (query.q) params.q = query.q
  if (query.sex) params.sex = query.sex
  if (query.is_active !== undefined) params.is_active = query.is_active
  params.page = query.page ?? 1
  params.size = query.size ?? 20
  return params
}

export const patientsApi = {
  list: async (query: PatientQuery = {}): Promise<Page<Patient>> => {
    const { data } = await api.get<Page<Patient>>('/patients', { params: patientParams(query) })
    return data
  },
  get: async (code: string): Promise<Patient> => {
    const { data } = await api.get<Patient>(`/patients/${encodeURIComponent(code)}`)
    return data
  },
  create: async (payload: PatientCreate): Promise<Patient> => {
    const { data } = await api.post<Patient>('/patients', payload)
    return data
  },
  update: async (code: string, payload: PatientUpdate): Promise<Patient> => {
    const { data } = await api.patch<Patient>(`/patients/${encodeURIComponent(code)}`, payload)
    return data
  },
  remove: async (code: string): Promise<Patient> => {
    const { data } = await api.delete<Patient>(`/patients/${encodeURIComponent(code)}`)
    return data
  },
  screenings: async (code: string): Promise<Page<ScreeningSummary>> => {
    const { data } = await api.get<Page<ScreeningSummary>>(
      `/patients/${encodeURIComponent(code)}/screenings`,
    )
    return data
  },
}

// --------------------------------------------------------------------------- #
// audit trail (admin)
// --------------------------------------------------------------------------- #
export interface AuditQuery {
  action?: string
  status?: string
  actor_id?: string
  page?: number
  size?: number
}

export interface AuditLog {
  id: string
  action: string
  status: string
  actor_id: string | null
  actor_email: string | null
  resource_type: string | null
  resource_id: string | null
  detail: Record<string, unknown> | null
  ip: string | null
  user_agent: string | null
  created_at: string
}

export const auditApi = {
  list: async (query: AuditQuery = {}): Promise<Page<AuditLog>> => {
    const params: Record<string, string | number> = {
      page: query.page ?? 1,
      size: query.size ?? 50,
    }
    if (query.action) params.action = query.action
    if (query.status) params.status = query.status
    if (query.actor_id) params.actor_id = query.actor_id
    const { data } = await api.get<Page<AuditLog>>('/audit-logs', { params })
    return data
  },
}

// --------------------------------------------------------------------------- #
// users (admin)
// --------------------------------------------------------------------------- #
export const usersApi = {
  list: async (query: { q?: string; role?: string; page?: number; size?: number } = {}) => {
    const params: Record<string, string | number> = { page: query.page ?? 1, size: query.size ?? 50 }
    if (query.q) params.q = query.q
    if (query.role) params.role = query.role
    const { data } = await api.get<Page<User>>('/users', { params })
    return data
  },
  create: async (payload: UserCreate): Promise<User> => {
    // Account creation lives behind POST /auth/register (admin only).
    const { data } = await api.post<User>('/auth/register', payload)
    return data
  },
  update: async (id: string, payload: UserUpdate): Promise<User> => {
    const { data } = await api.patch<User>(`/users/${id}`, payload)
    return data
  },
}
