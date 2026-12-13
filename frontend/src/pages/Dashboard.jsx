// ------------------------------------------------------------
// Dashboard page
//   1. This week at a glance (stat tiles)
//   2. Volume and workouts by week, month, or year
//        GET /api/summary/volume  (MySQL view + body weight from MongoDB)
//   3. Personal bests for Bench Press, Squat, Deadlift
//        GET /api/summary/prs     (MySQL: sets, sessions, exercises)
//   4. Body weight and body fat trends
//        GET /api/metrics         (MongoDB, user_date_unique index)
//   5. Recent workout notes
//        GET /api/notes           (MongoDB, user_date_desc index)
// Two measures never share a chart: volume and workouts get their
// own charts, and so do weight and body fat.
// ------------------------------------------------------------
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import * as api from '../api'
import { useUser } from '../UserContext'
import { daysAgo, formatDate, formatVolume, formatWeight, toDateInput, toDisplayWeight, weightUnit } from '../units'

const SERIES_COLOR = '#257de0' // one series per chart, so one color
const GRID_COLOR = '#e9ebef'
const AXIS_COLOR = '#6b7280'
const KG_PER_LB = 0.45359237

const FEELING = ['', 'Awful', 'Bad', 'Okay', 'Good', 'Great']

// ---------- Date helpers for the period buttons ----------
function mondayOf(d) {
  const copy = new Date(d)
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7))
  return copy
}

function periodStart(period) {
  const today = new Date()
  if (period === 'week') {
    const monday = mondayOf(today)
    monday.setDate(monday.getDate() - 7 * 11) // this week + 11 before
    return toDateInput(monday)
  }
  if (period === 'month') return toDateInput(new Date(today.getFullYear(), today.getMonth() - 11, 1))
  return undefined // year: all data
}

// Every period key from start to today, so empty weeks or months show as 0
// instead of disappearing from the chart
function allPeriodKeys(period, rows) {
  const today = new Date()
  const keys = []
  if (period === 'week') {
    const d = new Date(periodStart('week') + 'T00:00:00')
    while (d <= today) {
      keys.push(toDateInput(d))
      d.setDate(d.getDate() + 7)
    }
  } else if (period === 'month') {
    const d = new Date(periodStart('month') + 'T00:00:00')
    while (d <= today) {
      keys.push(toDateInput(d).slice(0, 7))
      d.setMonth(d.getMonth() + 1)
    }
  } else {
    const first = rows.length ? Number(rows[0].period) : today.getFullYear()
    for (let y = first; y <= today.getFullYear(); y++) keys.push(String(y))
  }
  return keys
}

function periodLabel(key, period, long = false) {
  if (period === 'year') return key
  if (period === 'month') {
    const d = new Date(key + '-01T00:00:00')
    return d.toLocaleDateString(undefined, long ? { month: 'long', year: 'numeric' } : { month: 'short' })
  }
  const d = new Date(key + 'T00:00:00')
  const text = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  return long ? `Week of ${text}` : text
}

// ---------- Small pieces ----------
function StatTile({ label, value, note }) {
  return (
    <div className="card stat-tile">
      <div className="muted small">{label}</div>
      <div className="stat-value">{value}</div>
      {note && <div className="muted small">{note}</div>}
    </div>
  )
}

function ButtonGroup({ options, value, onChange }) {
  return (
    <div className="row button-group">
      {options.map((o) => (
        <button key={o.value} className={value === o.value ? 'selected' : ''} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

function ChartTooltip({ active, payload, title, format }) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return (
    <div className="chart-tooltip">
      <div className="small muted">{title(row)}</div>
      <div>
        <span className="swatch" style={{ background: SERIES_COLOR }} />
        <strong>{format(payload[0].value, row)}</strong>
      </div>
    </div>
  )
}

function TableView({ columns, rows }) {
  return (
    <details className="table-view">
      <summary className="small muted">View as table</summary>
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.label}>{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c.label}>{c.value(r)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}

const axisProps = { stroke: AXIS_COLOR, fontSize: 12, tickLine: false, axisLine: false }

// ---------- 2. Volume and workouts ----------
function VolumeSection({ user }) {
  const [period, setPeriod] = useState('week')
  const [rows, setRows] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    api
      .getVolumeSummary(user.user_id, period, { start: periodStart(period), end: daysAgo(0) })
      .then((data) => {
        const byKey = new Map(data.rows.map((r) => [r.period, r]))
        const empty = { workouts: 0, sets: 0, volume_kg: 0, duration_min: 0 }
        setRows(
          allPeriodKeys(period, data.rows).map((key) => {
            const r = byKey.get(key) || { ...empty, period: key }
            return {
              ...r,
              label: periodLabel(r.period, period),
              volume: Math.round(isImperialUser(user) ? r.volume_kg / KG_PER_LB : r.volume_kg),
            }
          }),
        )
        setError(null)
      })
      .catch((e) => setError(e.message))
  }, [user, period])

  const unit = weightUnit(user)
  const title = (r) => periodLabel(r.period, period, true)

  return (
    <div className="card">
      <div className="row">
        <h2>Training volume</h2>
        <span className="spacer" />
        <ButtonGroup
          value={period}
          onChange={setPeriod}
          options={[
            { value: 'week', label: 'Weekly' },
            { value: 'month', label: 'Monthly' },
            { value: 'year', label: 'Yearly' },
          ]}
        />
      </div>
      <p className="muted small">
        Volume is weight x reps for every set. Bodyweight exercises add the body weight logged on that day (from
        MongoDB).
      </p>
      {error && <p className="error-text">{error}</p>}
      {rows.every((r) => r.workouts === 0) && !error ? (
        <p className="muted">No finished workouts in this range.</p>
      ) : (
        <div className="chart-pair">
          <div>
            <h3>Volume ({unit})</h3>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={GRID_COLOR} />
                <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" />
                <YAxis {...axisProps} width={56} tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : v)} />
                <Tooltip
                  cursor={{ fill: 'rgba(37,125,224,0.08)' }}
                  content={<ChartTooltip title={title} format={(v) => `${v.toLocaleString()} ${unit}`} />}
                />
                <Bar dataKey="volume" fill={SERIES_COLOR} radius={[4, 4, 0, 0]} maxBarSize={24} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div>
            <h3>Workouts</h3>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={GRID_COLOR} />
                <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" />
                <YAxis {...axisProps} width={32} allowDecimals={false} />
                <Tooltip
                  cursor={{ fill: 'rgba(37,125,224,0.08)' }}
                  content={
                    <ChartTooltip
                      title={title}
                      format={(v, r) => `${v} ${v === 1 ? 'workout' : 'workouts'} · ${r.sets} sets · ${r.duration_min} min`}
                    />
                  }
                />
                <Bar dataKey="workouts" fill={SERIES_COLOR} radius={[4, 4, 0, 0]} maxBarSize={24} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
      <TableView
        rows={[...rows].reverse()}
        columns={[
          { label: 'Period', value: title },
          { label: 'Workouts', value: (r) => r.workouts },
          { label: 'Sets', value: (r) => r.sets },
          { label: 'Minutes', value: (r) => r.duration_min.toLocaleString() },
          { label: `Volume (${unit})`, value: (r) => r.volume.toLocaleString() },
        ]}
      />
    </div>
  )
}

const isImperialUser = (user) => user?.unit_system === 'imperial'

// ---------- 3. Personal bests ----------
function PersonalBests({ user }) {
  const [prs, setPrs] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    api
      .getPersonalBests(user.user_id)
      .then((data) => {
        setPrs(data)
        setError(null)
      })
      .catch((e) => setError(e.message))
  }, [user])

  return (
    <div className="card">
      <h2>Personal bests</h2>
      {error && <p className="error-text">{error}</p>}
      <div className="grid">
        {prs.map((p) => (
          <div key={p.exercise_name} className="pr-card">
            <div className="muted small">{p.exercise_name}</div>
            {p.weight_kg === null ? (
              <div className="muted">Not done yet</div>
            ) : (
              <>
                <div className="stat-value">{formatWeight(p.weight_kg, user)}</div>
                <div className="small">
                  Heaviest set, {p.reps} {p.reps === 1 ? 'rep' : 'reps'} on {formatDate(p.achieved_on)}
                </div>
                <div className="pr-estimate small">
                  Estimated 1 rep max <strong>{formatWeight(p.est_1rm_kg, user)}</strong>
                  <div className="muted">
                    from {formatWeight(p.est_1rm_weight_kg, user)} x {p.est_1rm_reps} on {formatDate(p.est_1rm_on)}
                  </div>
                </div>
              </>
            )}
          </div>
        ))}
      </div>
      <p className="muted small">Estimated 1 rep max uses the Epley formula: weight x (1 + reps / 30).</p>
    </div>
  )
}

// ---------- 4. Body trends ----------
function TrendChart({ title, rows, dataKey, unit, digits = 1 }) {
  const points = rows.filter((r) => r[dataKey] !== undefined && r[dataKey] !== null)
  if (points.length === 0) {
    return (
      <div>
        <h3>{title}</h3>
        <p className="muted small">No entries in this range.</p>
      </div>
    )
  }
  const first = points[0][dataKey]
  const last = points[points.length - 1][dataKey]
  const change = last - first
  const values = points.map((p) => p[dataKey])
  const pad = Math.max(0.5, (Math.max(...values) - Math.min(...values)) * 0.15)

  return (
    <div>
      <h3>{title}</h3>
      <div className="small">
        <strong>
          {last.toFixed(digits)} {unit}
        </strong>{' '}
        <span className="muted">
          ({change >= 0 ? '+' : ''}
          {change.toFixed(digits)} {unit} in this range)
        </span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID_COLOR} />
          <XAxis
            dataKey="date"
            {...axisProps}
            minTickGap={40}
            tickFormatter={(d) => new Date(d + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
          />
          <YAxis
            {...axisProps}
            width={44}
            allowDecimals={false}
            domain={[Math.floor(Math.min(...values) - pad), Math.ceil(Math.max(...values) + pad)]}
          />
          <Tooltip
            cursor={{ stroke: AXIS_COLOR, strokeDasharray: '3 3' }}
            content={<ChartTooltip title={(r) => formatDate(r.date)} format={(v) => `${v.toFixed(digits)} ${unit}`} />}
          />
          <Line type="monotone" dataKey={dataKey} stroke={SERIES_COLOR} strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function BodyTrends({ user }) {
  const [days, setDays] = useState(90)
  const [rows, setRows] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    api
      .getMetrics(user.user_id, { start: daysAgo(days - 1), end: daysAgo(0) })
      .then((data) => {
        setRows(
          data.map((m) => ({
            ...m,
            weight: m.weight_kg === undefined ? undefined : toDisplayWeight(m.weight_kg, user),
          })),
        )
        setError(null)
      })
      .catch((e) => setError(e.message))
  }, [user, days])

  return (
    <div className="card">
      <div className="row">
        <h2>Body trends</h2>
        <span className="muted small">from MongoDB body_metrics</span>
        <span className="spacer" />
        <ButtonGroup
          value={days}
          onChange={setDays}
          options={[
            { value: 30, label: '30 days' },
            { value: 90, label: '90 days' },
            { value: 365, label: '1 year' },
          ]}
        />
      </div>
      {error && <p className="error-text">{error}</p>}
      <div className="chart-pair">
        <TrendChart title="Body weight" rows={rows} dataKey="weight" unit={weightUnit(user)} />
        <TrendChart title="Body fat" rows={rows} dataKey="body_fat_pct" unit="%" />
      </div>
      <TableView
        rows={[...rows].reverse()}
        columns={[
          { label: 'Date', value: (r) => formatDate(r.date) },
          { label: `Weight (${weightUnit(user)})`, value: (r) => r.weight ?? '-' },
          { label: 'Body fat (%)', value: (r) => r.body_fat_pct ?? '-' },
        ]}
      />
      <p className="muted small">
        Log new entries on the <Link to="/metrics">Body Metrics</Link> page.
      </p>
    </div>
  )
}

// ---------- 5. Recent notes ----------
function RecentNotes({ user }) {
  const [notes, setNotes] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    api
      .getNotes(user.user_id, { limit: 5 })
      .then((data) => {
        setNotes(data)
        setError(null)
      })
      .catch((e) => setError(e.message))
  }, [user])

  return (
    <div className="card">
      <div className="row">
        <h2>Recent notes</h2>
        <span className="muted small">newest 5, from MongoDB workout_notes</span>
      </div>
      {error && <p className="error-text">{error}</p>}
      {notes.length === 0 && !error && <p className="muted">No notes yet.</p>}
      <ul className="note-list">
        {notes.map((n) => (
          <li key={n.session_id}>
            <div className="row">
              <strong>{formatDate(n.date)}</strong>
              <span className="badge">Feeling {n.feeling} · {FEELING[n.feeling]}</span>
              <span className="badge">Soreness {n.soreness}</span>
              {(n.tags || []).map((t) => (
                <span key={t} className="badge badge-tag">
                  {t}
                </span>
              ))}
            </div>
            {n.text && <div className="muted">{n.text}</div>}
          </li>
        ))}
      </ul>
    </div>
  )
}

// ---------- 1. This week ----------
function ThisWeek({ user }) {
  const [week, setWeek] = useState(null)
  const [latest, setLatest] = useState(null)

  useEffect(() => {
    const monday = toDateInput(mondayOf(new Date()))
    api
      .getVolumeSummary(user.user_id, 'week', { start: monday, end: daysAgo(0) })
      .then((data) => setWeek(data.rows[0] || { workouts: 0, sets: 0, volume_kg: 0, duration_min: 0 }))
      .catch(() => setWeek(null))
    api
      .getLatestMetric(user.user_id)
      .then(setLatest)
      .catch(() => setLatest(null))
  }, [user])

  return (
    <div className="grid stat-row">
      <StatTile label="Workouts this week" value={week ? week.workouts : '-'} note={week ? `${week.sets} sets` : ''} />
      <StatTile label="Volume this week" value={week ? formatVolume(week.volume_kg, user) : '-'} />
      <StatTile label="Time trained this week" value={week ? `${week.duration_min} min` : '-'} />
      <StatTile
        label="Latest body weight"
        value={latest?.weight_kg !== undefined && latest ? formatWeight(latest.weight_kg, user) : '-'}
        note={latest ? formatDate(latest.date) : ''}
      />
    </div>
  )
}

// ---------- The page ----------
export default function Dashboard() {
  const { user } = useUser()
  if (!user) return <p className="muted">Pick a user first.</p>

  return (
    <section>
      <h1>Dashboard</h1>
      <ThisWeek user={user} />
      <VolumeSection user={user} />
      <PersonalBests user={user} />
      <BodyTrends user={user} />
      <RecentNotes user={user} />
    </section>
  )
}
