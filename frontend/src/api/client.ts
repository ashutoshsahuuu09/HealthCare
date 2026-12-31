import axios, { AxiosError } from 'axios'

export const TOKEN_KEY = 'hs_token'

/**
 * Single axios instance for the whole app.
 *
 * - baseURL is `/api/v1`, forwarded by the Vite dev proxy (and by nginx in
 *   the container image), so the frontend never hardcodes a host.
 * - the bearer token is attached from localStorage (not from the store) to
 *   avoid a circular import between `api` and `store/auth`.
 * - a 401 anywhere except the login call broadcasts `hs:unauthorized`, which
 *   the app listens to and turns into a logout + redirect.
 */
export const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30_000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error)) {
      const url = error.config?.url ?? ''
      if (error.response?.status === 401 && !url.includes('/auth/login')) {
        localStorage.removeItem(TOKEN_KEY)
        window.dispatchEvent(new Event('hs:unauthorized'))
      }
    }
    return Promise.reject(error)
  },
)

/**
 * Turn any thrown value into a message a human can act on.
 * FastAPI 422s carry a list of field errors; everything else carries `detail`.
 */
export function errorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error.message : 'Something went wrong'
  }
  const data = error.response?.data as
    | { detail?: string | Array<{ msg?: string; loc?: (string | number)[] }> }
    | undefined

  if (typeof data?.detail === 'string') {
    return data.detail
  }
  if (Array.isArray(data?.detail)) {
    return data.detail
      .map((item) => {
        const field = item.loc?.slice(1).join('.') || 'field'
        return `${field}: ${item.msg ?? 'invalid value'}`
      })
      .join(' · ')
  }
  if (!error.response) {
    return 'Cannot reach the API. Is the backend running on port 8000?'
  }
  return `Request failed (${error.response.status})`
}

export function isAxiosError(error: unknown): error is AxiosError {
  return axios.isAxiosError(error)
}
