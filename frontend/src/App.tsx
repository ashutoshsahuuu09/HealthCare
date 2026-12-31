import { useEffect } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { useAuth } from './store/auth'
import { Layout } from './components/Layout'
import { ProtectedRoute } from './components/ProtectedRoute'
import { DashboardPage } from './pages/DashboardPage'
import { HistoryPage } from './pages/HistoryPage'
import { LoginPage } from './pages/LoginPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PatientDetailPage } from './pages/PatientDetailPage'
import { PatientsPage } from './pages/PatientsPage'
import { ScreeningDRPage } from './pages/ScreeningDRPage'
import { ScreeningECGPage } from './pages/ScreeningECGPage'
import { UsersPage } from './pages/UsersPage'

export default function App() {
  const hydrate = useAuth((state) => state.hydrate)
  const logout = useAuth((state) => state.logout)
  const navigate = useNavigate()

  // Validate any stored token once on boot.
  useEffect(() => {
    void hydrate()
  }, [hydrate])

  // A 401 from anywhere in the app clears the session and returns to login.
  useEffect(() => {
    const onUnauthorized = () => {
      logout()
      navigate('/login', { replace: true })
    }
    window.addEventListener('hs:unauthorized', onUnauthorized)
    return () => window.removeEventListener('hs:unauthorized', onUnauthorized)
  }, [navigate, logout])

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/patients" element={<PatientsPage />} />
        <Route path="/patients/:code" element={<PatientDetailPage />} />
        <Route path="/screening/dr" element={<ScreeningDRPage />} />
        <Route path="/screening/ecg" element={<ScreeningECGPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/users" element={<UsersPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
