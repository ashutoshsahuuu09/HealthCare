import { create } from 'zustand'
import { authApi } from '../api/endpoints'
import { TOKEN_KEY } from '../api/client'
import type { User } from '../types'

interface AuthState {
  /** JWT, mirrored into localStorage so a reload keeps the session. */
  token: string | null
  user: User | null
  /** True while the stored token is being validated against /auth/me. */
  hydrating: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => void
  /** Validate the stored token and load the current user (called on boot). */
  hydrate: () => Promise<void>
  setUser: (user: User) => void
}

export const useAuth = create<AuthState>((set) => ({
  token: typeof localStorage !== 'undefined' ? localStorage.getItem(TOKEN_KEY) : null,
  user: null,
  // A stored token means we start in the "validating" state, so returning
  // users see a spinner instead of a login flash.
  hydrating: typeof localStorage !== 'undefined' && localStorage.getItem(TOKEN_KEY) !== null,

  login: async (email, password) => {
    const response = await authApi.login(email, password)
    localStorage.setItem(TOKEN_KEY, response.access_token)
    set({ token: response.access_token, user: response.user })
  },

  logout: () => {
    localStorage.removeItem(TOKEN_KEY)
    set({ token: null, user: null })
  },

  hydrate: async () => {
    if (!localStorage.getItem(TOKEN_KEY)) {
      set({ token: null, user: null, hydrating: false })
      return
    }
    set({ hydrating: true })
    try {
      const user = await authApi.me()
      set({ user, hydrating: false })
    } catch {
      // 401 is already handled by the interceptor (token cleared + event).
      set({ user: null, hydrating: false })
    }
  },

  setUser: (user) => set({ user }),
}))
