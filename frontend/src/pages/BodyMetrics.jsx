// ------------------------------------------------------------
// Body Metrics page
//   1. Form to log weight, body fat and waist for one day
//        POST   /api/metrics   (MongoDB, one entry per user per day)
//   2. Recent entries, newest first, with delete
//        GET    /api/metrics   (MongoDB, user_date_unique index)
//        DELETE /api/metrics
// Every field is optional, but at least one is needed.
// Values are typed in the user's units and saved in kg and cm.
// Picking a day that already has an entry fills the form with it,
// so saving again keeps the fields you did not change.
// ------------------------------------------------------------
import { useEffect, useState } from 'react'
import * as api from '../api'
import { useUser } from '../UserContext'
import {
  daysAgo,
  formatDate,
  lengthUnit,
  toCm,
  toDisplayLength,
  toDisplayWeight,
  toKg,
  weightUnit,
} from '../units'

const SHOW_ROWS = 30

export default function BodyMetrics() {
  const { user } = useUser()
  const [date, setDate] = useState(daysAgo(0))
  const [weight, setWeight] = useState('')
  const [bodyFat, setBodyFat] = useState('')
  const [waist, setWaist] = useState('')
  const [rows, setRows] = useState([])
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [confirmDay, setConfirmDay] = useState(null)

  // Is there already an entry for the picked date?
  const existing = rows.find((r) => r.date === date)

  function loadRows() {
    api
      .getMetrics(user.user_id, { start: daysAgo(365), end: daysAgo(0) })
      .then((data) => {
        setRows([...data].reverse().slice(0, SHOW_ROWS))
        setError(null)
      })
      .catch((e) => setError(e.message))
  }

  useEffect(() => {
    if (user) loadRows()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  // When the picked day already has an entry, fill the form with it.
  // Saving replaces the whole day, so this keeps fields you did not touch.
  useEffect(() => {
    const show = (value) => (value === undefined || value === null ? '' : String(value))
    setWeight(show(existing ? toDisplayWeight(existing.weight_kg, user) : null))
    setBodyFat(show(existing?.body_fat_pct))
    setWaist(show(existing ? toDisplayLength(existing.waist_cm, user) : null))
  }, [existing, user])

  if (!user) return <p className="muted">Pick a user first.</p>

  async function handleSave(e) {
    e.preventDefault()
    setMessage(null)

    if (weight === '' && bodyFat === '' && waist === '') {
      setError('Enter at least one measurement.')
      return
    }

    // Convert from the user's units to kg and cm before saving (units.js)
    const body = { user_id: user.user_id, date }
    if (weight !== '') body.weight_kg = toKg(weight, user)
    if (bodyFat !== '') body.body_fat_pct = Number(bodyFat)
    if (waist !== '') body.waist_cm = toCm(waist, user)

    // Same limits as the backend (METRIC_RANGES in app.py), shown in the user's units
    const outOfRange =
      (body.weight_kg !== undefined && (body.weight_kg < 20 || body.weight_kg > 400) &&
        `Weight must be between ${toDisplayWeight(20, user)} and ${toDisplayWeight(400, user)} ${weightUnit(user)}.`) ||
      (body.body_fat_pct !== undefined && (body.body_fat_pct < 2 || body.body_fat_pct > 70) &&
        'Body fat must be between 2 and 70 %.') ||
      (body.waist_cm !== undefined && (body.waist_cm < 30 || body.waist_cm > 200) &&
        `Waist must be between ${toDisplayLength(30, user)} and ${toDisplayLength(200, user)} ${lengthUnit(user)}.`)
    if (outOfRange) {
      setError(outOfRange)
      return
    }

    try {
      await api.logMetric(body)
      setError(null)
      setMessage(`${existing ? 'Updated' : 'Saved'} ${formatDate(date)}.`)
      loadRows()
    } catch (err) {
      setError(err.message)
    }
  }

  async function handleDelete(day) {
    setConfirmDay(null)
    try {
      await api.deleteMetric(user.user_id, day)
      setError(null)
      setMessage(`Deleted ${formatDate(day)}.`)
      loadRows()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h1>Body metrics</h1>

      <div className="card">
        <h2>Log a day</h2>
        <p className="muted small">
          Fill in any of the fields. Logging the same day again replaces that day's entry.
        </p>
        <form onSubmit={handleSave} className="row">
          <label>
            Date
            <input type="date" value={date} max={daysAgo(0)} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label>
            Weight ({weightUnit(user)})
            <input type="number" step="0.1" value={weight} onChange={(e) => setWeight(e.target.value)} />
          </label>
          <label>
            Body fat (%)
            <input type="number" step="0.1" value={bodyFat} onChange={(e) => setBodyFat(e.target.value)} />
          </label>
          <label>
            Waist ({lengthUnit(user)})
            <input type="number" step="0.1" value={waist} onChange={(e) => setWaist(e.target.value)} />
          </label>
          <button type="submit" className="primary">
            {existing ? 'Update day' : 'Save'}
          </button>
        </form>
        {existing && <p className="muted small">This day already has an entry. The form shows it so you can edit it.</p>}
        {error && <div className="message message-error">{error}</div>}
        {message && <div className="message message-ok">{message}</div>}
      </div>

      <div className="card">
        <div className="row">
          <h2>Recent entries</h2>
          <span className="muted small">newest {SHOW_ROWS}, from MongoDB body_metrics</span>
        </div>
        {rows.length === 0 && !error && <p className="muted">No entries yet.</p>}
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Weight ({weightUnit(user)})</th>
              <th>Body fat (%)</th>
              <th>Waist ({lengthUnit(user)})</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.date}>
                <td>{formatDate(r.date)}</td>
                <td>{r.weight_kg !== undefined ? toDisplayWeight(r.weight_kg, user) : '-'}</td>
                <td>{r.body_fat_pct ?? '-'}</td>
                <td>{r.waist_cm !== undefined ? toDisplayLength(r.waist_cm, user) : '-'}</td>
                <td className="actions">
                  <button
                    onClick={() => {
                      setDate(r.date)
                      setMessage(null)
                      window.scrollTo({ top: 0, behavior: 'smooth' })
                    }}
                  >
                    Edit
                  </button>
                  {confirmDay === r.date ? (
                    <>
                      <button className="danger" onClick={() => handleDelete(r.date)}>
                        Yes, delete
                      </button>
                      <button onClick={() => setConfirmDay(null)}>No</button>
                    </>
                  ) : (
                    <button className="danger" onClick={() => setConfirmDay(r.date)}>
                      Delete
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}