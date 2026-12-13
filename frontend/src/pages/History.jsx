// ------------------------------------------------------------
// History page
// Top: date range filter (GET /api/sessions with start and end).
// Table: one row per session, newest first. Click a row to open it.
// A link like /history?session=210 opens that session directly.
// Detail card for the opened session:
//   - edit start time and duration (PUT /api/sessions/:id)
//   - edit, add, or delete sets (shared ExerciseBlock)
//   - add, edit, or delete the note (MongoDB)
//   - save the session as a new plan
//   - delete the session (MySQL sets and MongoDB note)
// ------------------------------------------------------------
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import * as api from '../api'
import { useUser } from '../UserContext'
import ExerciseBlock, { blocksFromSets } from '../components/ExerciseBlock'
import NoteForm from '../components/NoteForm'
import { daysAgo, formatDate, formatDuration, formatTime, formatVolume } from '../units'

const RANGES = [
  { label: '7 days', days: 7 },
  { label: '30 days', days: 30 },
  { label: '90 days', days: 90 },
  { label: '1 year', days: 365 },
]

const FEELING = ['', 'Awful', 'Bad', 'Okay', 'Good', 'Great']
const SORENESS = ['', 'None', 'Light', 'Some', 'Sore', 'Very sore']

// "2026-12-12T18:30:00" -> "2026-12-12T18:30" for <input type="datetime-local">
const toDateTimeInput = (iso) => iso.slice(0, 16)

// ---------- Edit start time and duration ----------
function TimeEditor({ session, onSaved, onError }) {
  const [editing, setEditing] = useState(false)
  const [startedAt, setStartedAt] = useState('')
  const [minutes, setMinutes] = useState('')
  const [busy, setBusy] = useState(false)

  function open() {
    setStartedAt(toDateTimeInput(session.started_at))
    setMinutes(session.duration_sec === null ? '' : String(Math.round(session.duration_sec / 60)))
    setEditing(true)
  }

  async function save() {
    const changes = { started_at: startedAt + ':00' }
    if (minutes !== '') changes.duration_sec = Math.round(Number(minutes) * 60)
    setBusy(true)
    try {
      await api.updateSession(session.session_id, changes)
      setEditing(false)
      await onSaved('Session time updated.')
    } catch (e) {
      onError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!editing) {
    return (
      <div className="row">
        <span>
          {formatDate(session.started_at)} at {formatTime(session.started_at)} · {formatDuration(session.duration_sec)}
        </span>
        <button onClick={open}>Edit time</button>
      </div>
    )
  }

  return (
    <div className="row add-set">
      <label>
        Started
        <input type="datetime-local" value={startedAt} onChange={(e) => setStartedAt(e.target.value)} />
      </label>
      <label>
        Duration (minutes)
        <input type="number" min="0" step="1" value={minutes} onChange={(e) => setMinutes(e.target.value)} />
      </label>
      <button className="primary" onClick={save} disabled={busy || !startedAt}>
        Save
      </button>
      <button onClick={() => setEditing(false)} disabled={busy}>
        Cancel
      </button>
    </div>
  )
}

// ---------- Note: show, edit, delete ----------
function NoteSection({ session, onChanged, onError }) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const note = session.note

  async function remove() {
    setBusy(true)
    try {
      await api.deleteNote(session.session_id)
      await onChanged('Note deleted.')
    } catch (e) {
      onError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (editing) {
    return (
      <NoteForm
        sessionId={session.session_id}
        initial={note}
        onSaved={async () => {
          setEditing(false)
          await onChanged('Note saved.')
        }}
        onCancel={() => setEditing(false)}
      />
    )
  }

  if (!note) {
    return (
      <div className="row">
        <span className="muted">No note for this session.</span>
        <button onClick={() => setEditing(true)}>Add note</button>
      </div>
    )
  }

  return (
    <div>
      <div className="row">
        <span className="badge">Feeling {note.feeling} · {FEELING[note.feeling]}</span>
        <span className="badge">Soreness {note.soreness} · {SORENESS[note.soreness]}</span>
        {(note.tags || []).map((t) => (
          <span key={t} className="badge badge-tag">
            {t}
          </span>
        ))}
      </div>
      {note.text && <p>{note.text}</p>}
      <div className="row">
        <button onClick={() => setEditing(true)}>Edit note</button>
        <button className="danger" onClick={remove} disabled={busy}>
          Delete note
        </button>
      </div>
    </div>
  )
}

// ---------- Save as plan ----------
function SaveAsPlan({ session, onSaved, onError }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)

  async function save() {
    setBusy(true)
    try {
      await api.saveSessionAsPlan(session.session_id, { name: name.trim() })
      setOpen(false)
      setName('')
      await onSaved(`Saved as plan "${name.trim()}".`)
    } catch (e) {
      onError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} disabled={session.sets.length === 0}>
        Save as plan
      </button>
    )
  }
  return (
    <span className="row">
      <input autoFocus placeholder="Plan name" value={name} onChange={(e) => setName(e.target.value)} />
      <button className="primary" onClick={save} disabled={busy || !name.trim()}>
        Save
      </button>
      <button onClick={() => setOpen(false)}>Cancel</button>
    </span>
  )
}

// ---------- Detail card for one session ----------
function SessionDetail({ sessionId, user, onClose, onListChanged }) {
  const [session, setSession] = useState(null)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      setSession(await api.getSession(sessionId))
      setError(null)
    } catch (e) {
      setError(e.message)
    }
  }, [sessionId])

  useEffect(() => {
    setSession(null)
    setMessage(null)
    setConfirmDelete(false)
    load()
  }, [load])

  // After any change: reload this session and the list (volume and counts change)
  const changed = useCallback(
    async (msg) => {
      if (typeof msg === 'string') setMessage(msg)
      await load()
      onListChanged()
    },
    [load, onListChanged],
  )

  async function handleDelete() {
    setBusy(true)
    try {
      const result = await api.deleteSession(sessionId)
      onListChanged(result.note_deleted ? 'Session and its note deleted.' : 'Session deleted.')
      onClose()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  if (!session) {
    return <div className="card">{error ? <p className="error-text">{error}</p> : <p className="muted">Loading...</p>}</div>
  }

  return (
    <div className="card detail">
      <div className="row">
        <h2>{session.plan_name || 'No plan'}</h2>
        <span className="muted small">Session #{session.session_id}</span>
        <span className="spacer" />
        <SaveAsPlan session={session} onSaved={changed} onError={setError} />
        {confirmDelete ? (
          <span className="row">
            <span className="small">Delete session, sets, and note?</span>
            <button className="danger" onClick={handleDelete} disabled={busy}>
              Yes, delete
            </button>
            <button onClick={() => setConfirmDelete(false)}>No</button>
          </span>
        ) : (
          <button className="danger" onClick={() => setConfirmDelete(true)}>
            Delete session
          </button>
        )}
        <button onClick={onClose}>Close</button>
      </div>

      {error && <div className="message message-error">{error}</div>}
      {message && <div className="message message-ok">{message}</div>}

      <TimeEditor session={session} onSaved={changed} onError={setError} />

      <h3 className="section-title">Note (MongoDB)</h3>
      <NoteSection session={session} onChanged={changed} onError={setError} />

      <h3 className="section-title">Sets (MySQL)</h3>
      {session.sets.length === 0 && <p className="muted">No sets logged.</p>}
      {blocksFromSets(session.sets).map((block) => (
        <ExerciseBlock
          key={block.exercise_id}
          block={block}
          user={user}
          sessionId={session.session_id}
          onChange={changed}
          onError={setError}
        />
      ))}
    </div>
  )
}

// ---------- The page ----------
export default function History() {
  const { user } = useUser()
  const [searchParams, setSearchParams] = useSearchParams()
  const [start, setStart] = useState(daysAgo(29))
  const [end, setEnd] = useState(daysAgo(0))
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  // ?session=ID in the address opens that session (links from the Muscle Map)
  const [openId, setOpenId] = useState(() => Number(searchParams.get('session')) || null)

  const loadList = useCallback(async () => {
    if (!user) return
    setLoading(true)
    try {
      setSessions(await api.getSessions(user.user_id, { start, end }))
      setError(null)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [user, start, end])

  useEffect(() => {
    loadList()
  }, [loadList])

  // Switching from one user to another closes the open session.
  // Users loading for the first time does not, so a ?session=ID link stays open.
  const previousUserId = useRef(user?.user_id ?? null)
  useEffect(() => {
    const id = user?.user_id ?? null
    if (previousUserId.current !== null && id !== previousUserId.current) {
      setOpenId(null)
      setMessage(null)
    }
    previousUserId.current = id
  }, [user])

  // Clear ?session=ID from the address once it has been used
  useEffect(() => {
    if (searchParams.get('session')) setSearchParams({}, { replace: true })
  }, [searchParams, setSearchParams])

  const onListChanged = useCallback(
    (msg) => {
      if (typeof msg === 'string') setMessage(msg)
      loadList()
    },
    [loadList],
  )

  function openSession(id) {
    setOpenId(id)
    setMessage(null)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  if (!user) return <p className="muted">Pick a user first.</p>

  const totalVolume = sessions.reduce((sum, s) => sum + s.total_volume_kg, 0)
  const totalSets = sessions.reduce((sum, s) => sum + s.set_count, 0)

  return (
    <section>
      <h1>History</h1>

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
      </div>

      {error && <div className="message message-error">{error}</div>}
      {message && <div className="message message-ok">{message}</div>}

      {openId && (
        <SessionDetail
          key={openId}
          sessionId={openId}
          user={user}
          onClose={() => setOpenId(null)}
          onListChanged={onListChanged}
        />
      )}

      <div className="card">
        <div className="row">
          <h2>
            {sessions.length} {sessions.length === 1 ? 'workout' : 'workouts'}
          </h2>
          <span className="muted">
            {totalSets} sets · {formatVolume(totalVolume, user)} total volume
          </span>
          {loading && <span className="muted small">Loading...</span>}
        </div>
        {sessions.length === 0 && !loading ? (
          <p className="muted">No workouts in this date range.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Time</th>
                <th>Plan</th>
                <th>Duration</th>
                <th>Exercises</th>
                <th>Sets</th>
                <th>Volume</th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((s) => (
                <tr
                  key={s.session_id}
                  className={`clickable ${openId === s.session_id ? 'row-open' : ''}`}
                  onClick={() => openSession(s.session_id)}
                >
                  <td>{formatDate(s.started_at)}</td>
                  <td>{formatTime(s.started_at)}</td>
                  <td>{s.plan_name || <span className="muted">No plan</span>}</td>
                  <td>{formatDuration(s.duration_sec)}</td>
                  <td>{s.exercise_count}</td>
                  <td>{s.set_count}</td>
                  <td>{formatVolume(s.total_volume_kg, user)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  )
}
