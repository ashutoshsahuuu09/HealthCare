import { AxiosError, AxiosHeaders } from 'axios'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { authApi } from '../api/endpoints'
import { useAuth } from '../store/auth'
import { LoginPage } from './LoginPage'

vi.mock('../api/endpoints', () => ({
  authApi: { login: vi.fn(), me: vi.fn() },
  patientsApi: { list: vi.fn(), get: vi.fn() },
  usersApi: { list: vi.fn() },
  auditApi: { list: vi.fn() },
}))

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <LoginPage />
    </MemoryRouter>,
  )
}

beforeEach(() => {
  useAuth.setState({ token: null, user: null, hydrating: false })
})

describe('LoginPage', () => {
  it('renders the form and the disclaimer', () => {
    renderLogin()
    expect(screen.getByRole('heading', { name: 'HealthCare' })).toBeInTheDocument()
    expect(screen.getByLabelText('E-mail')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.getByText(/not a medical diagnosis/i)).toBeInTheDocument()
  })

  it('fills the form from a demo account chip', async () => {
    const user = userEvent.setup()
    renderLogin()

    await user.click(screen.getByRole('button', { name: /Administrator/ }))

    expect(screen.getByLabelText('E-mail')).toHaveValue('admin@screening.example.com')
    expect(screen.getByLabelText('Password')).toHaveValue('Admin@12345')
  })

  it('shows the API error when credentials are rejected', async () => {
    const user = userEvent.setup()
    const failure = new AxiosError(
      'Request failed',
      'ERR_BAD_REQUEST',
      undefined,
      undefined,
      { status: 401, statusText: 'Unauthorized', headers: {}, config: { headers: new AxiosHeaders() }, data: { detail: 'Invalid credentials' } },
    )
    vi.mocked(authApi.login).mockRejectedValue(failure)

    renderLogin()
    await user.type(screen.getByLabelText('E-mail'), 'nobody@example.com')
    await user.type(screen.getByLabelText('Password'), 'wrong-password')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('Invalid credentials')).toBeInTheDocument()
    // the session must not be created
    expect(useAuth.getState().token).toBeNull()
  })

  it('stores the token on success', async () => {
    const user = userEvent.setup()
    vi.mocked(authApi.login).mockResolvedValue({
      access_token: 'jwt-token',
      token_type: 'bearer',
      expires_in: 28800,
      user: {
        id: 'u1',
        email: 'admin@screening.example.com',
        full_name: 'Admin Person',
        role: 'admin',
        is_active: true,
        last_login_at: null,
        created_at: '2026-01-01T00:00:00Z',
      },
    })

    renderLogin()
    await user.type(screen.getByLabelText('E-mail'), 'admin@screening.example.com')
    await user.type(screen.getByLabelText('Password'), 'Admin@12345')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await vi.waitFor(() => useAuth.getState().token)).toBe('jwt-token')
    expect(useAuth.getState().user?.role).toBe('admin')
    expect(localStorage.getItem('hs_token')).toBe('jwt-token')
  })
})
