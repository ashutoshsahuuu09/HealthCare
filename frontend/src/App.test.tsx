import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { auditApi, authApi, patientsApi } from './api/endpoints'
import { useAuth } from './store/auth'
import { useScreenings } from './store/screenings'
import type { Patient, User } from './types'

vi.mock('./api/endpoints', () => ({
  authApi: { login: vi.fn(), me: vi.fn() },
  patientsApi: { list: vi.fn(), get: vi.fn(), create: vi.fn(), update: vi.fn(), remove: vi.fn(), screenings: vi.fn() },
  usersApi: { list: vi.fn(), create: vi.fn(), update: vi.fn() },
  auditApi: { list: vi.fn() },
}))

const admin: User = {
  id: 'u1',
  email: 'admin@screening.example.com',
  full_name: 'Admin Person',
  role: 'admin',
  is_active: true,
  last_login_at: '2026-01-01T00:00:00Z',
  created_at: '2025-01-01T00:00:00Z',
}

const patient: Patient = {
  id: 'p1',
  patient_id: 'PAT-DEMO001',
  full_name: 'Demo Patient',
  date_of_birth: '1990-04-04',
  sex: 'female',
  phone: null,
  notes: null,
  is_active: true,
  created_by: 'u1',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

function renderApp(path = '/dashboard') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

beforeEach(() => {
  localStorage.clear()
  useAuth.setState({ token: null, user: null, hydrating: false })
  useScreenings.setState({ items: [] })
})

describe('routing guards', () => {
  it('sends signed-out visitors to the login page', async () => {
    renderApp('/patients')
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.getByLabelText('E-mail')).toBeInTheDocument()
  })

  it('renders the dashboard for a signed-in user', async () => {
    localStorage.setItem('hs_token', 'stored-token')
    useAuth.setState({ token: 'stored-token', hydrating: true })
    vi.mocked(authApi.me).mockResolvedValue(admin)
    vi.mocked(patientsApi.list).mockResolvedValue({
      items: [patient],
      total: 3,
      page: 1,
      size: 20,
      pages: 1,
    })
    vi.mocked(auditApi.list).mockResolvedValue({ items: [], total: 0, page: 1, size: 8, pages: 0 })

    renderApp()

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(
      screen.getByText(
        (_content, element) =>
          element?.tagName === 'P' && element.textContent === 'Welcome back, Admin.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Demo Patient')).toBeInTheDocument()
    expect(screen.getByText('No retina screenings yet')).toBeInTheDocument()
    expect(screen.getByText('Sign out')).toBeInTheDocument()
  })

  it('shows a spinner while a stored token is being validated', async () => {
    localStorage.setItem('hs_token', 'stored-token')
    useAuth.setState({ token: 'stored-token', hydrating: true })
    vi.mocked(authApi.me).mockReturnValue(new Promise(() => {})) // never resolves

    renderApp()

    expect(screen.getByText('Restoring session…')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign in' })).not.toBeInTheDocument()
  })

  it('logs out and returns to login when any request answers 401', async () => {
    localStorage.setItem('hs_token', 'stored-token')
    useAuth.setState({ token: 'stored-token', hydrating: true })
    vi.mocked(authApi.me).mockResolvedValue(admin)
    vi.mocked(patientsApi.list).mockResolvedValue({ items: [], total: 0, page: 1, size: 20, pages: 0 })
    vi.mocked(auditApi.list).mockResolvedValue({ items: [], total: 0, page: 1, size: 8, pages: 0 })

    renderApp()
    await screen.findByRole('heading', { name: 'Dashboard' })

    window.dispatchEvent(new Event('hs:unauthorized'))

    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(useAuth.getState().token).toBeNull()
    expect(localStorage.getItem('hs_token')).toBeNull()
  })

  it('shows the 404 page for unknown routes', async () => {
    localStorage.setItem('hs_token', 'stored-token')
    useAuth.setState({ token: 'stored-token', hydrating: true })
    vi.mocked(authApi.me).mockResolvedValue(admin)

    renderApp('/no-such-page')

    expect(await screen.findByText('Page not found')).toBeInTheDocument()
  })
})
