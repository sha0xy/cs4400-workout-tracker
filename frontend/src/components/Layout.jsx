// ------------------------------------------------------------
// Layout: top bar (app name, page links, user picker, database
// status) shown on every page. The current page renders in <Outlet />.
// ------------------------------------------------------------
import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { getHealth } from '../api'
import { useUser } from '../UserContext'
import { formatHeight } from '../units'

const PAGES = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/log', label: 'Log Session' },
  { to: '/history', label: 'History' },
  { to: '/muscles', label: 'Muscle Map' },
  { to: '/metrics', label: 'Body Metrics' },
  { to: '/plans', label: 'Plans' },
]

function DatabaseStatus() {
  const [health, setHealth] = useState(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setFailed(true))
  }, [])

  if (failed) return <span className="status status-bad">Backend offline</span>
  if (!health) return <span className="status">Checking...</span>

  const mysqlOk = health.mysql && !health.mysql.error
  const mongoOk = health.mongodb && !health.mongodb.error
  return (
    <span className="status-group">
      <span className={`status ${mysqlOk ? 'status-ok' : 'status-bad'}`}>MySQL</span>
      <span className={`status ${mongoOk ? 'status-ok' : 'status-bad'}`}>MongoDB</span>
    </span>
  )
}

function UserPicker() {
  const { users, user, setUserId, loading, error } = useUser()

  if (loading) return <span className="muted">Loading users...</span>
  if (error) return <span className="error-text">{error}</span>

  return (
    <label className="user-picker">
      <span className="muted">User</span>
      <select value={user?.user_id ?? ''} onChange={(e) => setUserId(Number(e.target.value))}>
        {users.map((u) => (
          <option key={u.user_id} value={u.user_id}>
            {u.name}
          </option>
        ))}
      </select>
      {user && (
        <span className="muted small">
          {formatHeight(user.height_cm, user)} · {user.unit_system}
        </span>
      )}
    </label>
  )
}

export default function Layout() {
  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-row">
          <span className="brand">Workout Tracker</span>
          <UserPicker />
          <DatabaseStatus />
        </div>
        <nav className="nav">
          {PAGES.map((p) => (
            <NavLink key={p.to} to={p.to} end={p.end} className="nav-link">
              {p.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  )
}
