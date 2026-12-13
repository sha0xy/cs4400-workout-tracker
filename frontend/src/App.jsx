// ------------------------------------------------------------
// App: the list of pages. Each path shows one page inside Layout.
// ------------------------------------------------------------
import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import LogSession from './pages/LogSession'
import History from './pages/History'
import Dashboard from './pages/Dashboard'
import MuscleMap from './pages/MuscleMap'
import BodyMetrics from './pages/BodyMetrics'
import Plans from './pages/Plans'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="log" element={<LogSession />} />
        <Route path="history" element={<History />} />
        <Route path="muscles" element={<MuscleMap />} />
        <Route path="metrics" element={<BodyMetrics />} />
        <Route path="plans" element={<Plans />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
