// ------------------------------------------------------------
// Muscle Map page
// A grid of all 19 muscles, grouped by body area. Each tile is
// shaded by how many sets trained that muscle in the date range.
//   GET /api/summary/muscles  joins muscles, exercise_muscles,
//                             sets, and sessions (4 tables)
// Click a muscle to list the sessions that trained it.
//   GET /api/muscles/:id/sessions  joins sessions, sets,
//                             exercise_muscles, exercises, plans
// Both respond to the date range and the "count" toggle.
// ------------------------------------------------------------
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../api'
import { useUser } from '../UserContext'
import { daysAgo, formatDate, formatTime } from '../units'

const GROUPS = [
  { key: 'chest', label: 'Chest' },
  { key: 'back', label: 'Back' },
  { key: 'shoulders', label: 'Shoulders' },
  { key: 'arms', label: 'Arms' },
  { key: 'core', label: 'Core' },
  { key: 'legs', label: 'Legs' },
]

const RANGES = [
  { label: '7 days', days: 7 },
  { label: '30 days', days: 30 },
  { label: '90 days', days: 90 },
]

// One blue, light to dark: more sets = darker. Gray means not trained.
const NOT_TRAINED = { fill: '#eef0f3', text: '#6b7280' }
const SHADES = [
  { fill: '#cce3fd', text: '#1d2330' },
  { fill: '#9dc8f7', text: '#1d2330' },
  { fill: '#519ced', text: '#ffffff' },
  { fill: '#2370cd', text: '#ffffff' },
  { fill: '#0e3d7e', text: '#ffffff' },
]

// Split 1..max into 5 equal steps. Returns the step index for a count.
function shadeIndex(count, max) {
  if (count === 0 || max === 0) return -1
  return Math.min(SHADES.length - 1, Math.floor(((count - 1) / max) * SHADES.length))
}

// Range of counts that falls in each step, for the legend
function legendSteps(max) {
  const steps = []
  for (let i = 0; i < SHADES.length; i++) {
    const low = Math.floor((i * max) / SHADES.length) + 1
    const high = Math.floor(((i + 1) * max) / SHADES.length)
    if (high >= low) steps.push({ ...SHADES[i], label: low === high ? `${low}` : `${low} to ${high}` })
  }
  return steps
}

function MuscleSessions({ muscle, user, start, end, primaryOnly, onClose }) {
  const [sessions, setSessions] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    setSessions(null)
    api
      .getMuscleSessions(muscle.muscle_id, user.user_id, { start, end, role: primaryOnly ? 'primary' : undefined })
      .then((data) => {
        setSessions(data)
        setError(null)
      })
      .catch((e) => setError(e.message))
  }, [muscle, user, start, end, primaryOnly])

  return (
    <div className="card detail">
      <div className="row">
        <h2>{muscle.name}</h2>
        <span className="muted small">
          {sessions ? `${sessions.length} ${sessions.length === 1 ? 'session' : 'sessions'}` : ''}
          {primaryOnly ? ' · main target only' : ' · main target or helper'}
        </span>
        <span className="spacer" />
        <button onClick={onClose}>Close</button>
      </div>
      {error && <p className="error-text">{error}</p>}
      {!sessions && !error && <p className="muted">Loading...</p>}
      {sessions && sessions.length === 0 && <p className="muted">No sessions trained this muscle in the range.</p>}
      {sessions && sessions.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Plan</th>
              <th>Sets for {muscle.name}</th>
              <th>Exercises</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {sessions.map((s) => (
              <tr key={s.session_id}>
                <td>
                  {formatDate(s.started_at)} <span className="muted small">{formatTime(s.started_at)}</span>
                </td>
                <td>{s.plan_name || <span className="muted">No plan</span>}</td>
                <td>{s.muscle_sets}</td>
                <td>{s.exercises}</td>
                <td>
                  <Link to={`/history?session=${s.session_id}`}>Open</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default function MuscleMap() {
  const { user } = useUser()
  const [start, setStart] = useState(daysAgo(29))
  const [end, setEnd] = useState(daysAgo(0))
  const [primaryOnly, setPrimaryOnly] = useState(false)
  const [muscles, setMuscles] = useState([])
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    if (!user) return
    api
      .getMuscleMap(user.user_id, { start, end })
      .then((data) => {
        setMuscles(data)
        setError(null)
      })
      .catch((e) => setError(e.message))
  }, [user, start, end])

  // Switching users closes the open muscle
  useEffect(() => setSelected(null), [user])

  if (!user) return <p className="muted">Pick a user first.</p>

  const countOf = (m) => (primaryOnly ? m.primary_sets : m.total_sets)
  const max = Math.max(0, ...muscles.map(countOf))
  const notTrained = muscles.filter((m) => countOf(m) === 0)

  return (
    <section>
      <h1>Muscle Map</h1>

      <div className="card row">
        <label>
          From
          <input type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label>
          To
          <input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
        </label>
        {RANGES.map((r) => (
          <button
            key={r.days}
            className={start === daysAgo(r.days - 1) && end === daysAgo(0) ? 'selected' : ''}
            onClick={() => {
              setStart(daysAgo(r.days - 1))
              setEnd(daysAgo(0))
            }}
          >
            {r.label}
          </button>
        ))}
        <span className="spacer" />
        <div className="row button-group">
          <span className="small muted">Count</span>
          <button className={!primaryOnly ? 'selected' : ''} onClick={() => setPrimaryOnly(false)}>
            All sets
          </button>
          <button className={primaryOnly ? 'selected' : ''} onClick={() => setPrimaryOnly(true)}>
            Main target only
          </button>
        </div>
      </div>

      {error && <div className="message message-error">{error}</div>}

      {selected && (
        <MuscleSessions
          key={selected.muscle_id}
          muscle={selected}
          user={user}
          start={start}
          end={end}
          primaryOnly={primaryOnly}
          onClose={() => setSelected(null)}
        />
      )}

      <div className="card">
        <div className="row">
          <h2>Sets per muscle</h2>
          <span className="muted small">
            {primaryOnly
              ? 'Counts sets where the muscle was a main target.'
              : 'Counts sets where the muscle was a main target or a helper.'}{' '}
            Click a muscle to see its sessions.
          </span>
        </div>

        <div className="muscle-legend row">
          <span className="legend-item">
            <span className="legend-swatch" style={{ background: NOT_TRAINED.fill }} /> 0 sets
          </span>
          {legendSteps(max).map((s) => (
            <span key={s.label} className="legend-item">
              <span className="legend-swatch" style={{ background: s.fill }} /> {s.label} sets
            </span>
          ))}
        </div>

        <div className="muscle-groups">
          {GROUPS.map((g) => {
            const list = muscles.filter((m) => m.muscle_group === g.key)
            const groupSets = list.reduce((sum, m) => sum + countOf(m), 0)
            return (
              <div key={g.key} className="muscle-group">
                <div className="row">
                  <h3>{g.label}</h3>
                  <span className="muted small">{groupSets} sets</span>
                </div>
                <div className="muscle-tiles">
                  {list.map((m) => {
                    const count = countOf(m)
                    const i = shadeIndex(count, max)
                    const shade = i < 0 ? NOT_TRAINED : SHADES[i]
                    const isOpen = selected?.muscle_id === m.muscle_id
                    return (
                      <button
                        key={m.muscle_id}
                        className={`muscle-tile ${isOpen ? 'open' : ''}`}
                        style={{ background: shade.fill, color: shade.text }}
                        onClick={() => setSelected(isOpen ? null : m)}
                        title={`${m.name}: ${m.primary_sets} main target sets, ${m.secondary_sets} helper sets`}
                        aria-label={`${m.name}, ${count} sets`}
                      >
                        <span className="muscle-name">{m.name}</span>
                        <span className="muscle-count">{count}</span>
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>

        {muscles.length > 0 && notTrained.length > 0 && (
          <p className="small">
            <strong>Not trained in this range:</strong> {notTrained.map((m) => m.name).join(', ')}
          </p>
        )}
      </div>
    </section>
  )
}
