// ------------------------------------------------------------
// Log Session page
// 1. Pick a plan (or no plan) and start the timer.
// 2. Log sets for each exercise. Add exercises with the picker.
// 3. Stop. If the plan changed, ask to update it. With no plan,
//    offer to save the workout as a new plan.
// 4. Add a note (MongoDB), then done.
// All weights are typed in the user's units and sent as kg.
// ------------------------------------------------------------
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../api'
import { useUser } from '../UserContext'
import ExercisePicker, { CATEGORY_LABELS } from '../components/ExercisePicker'
import NoteForm from '../components/NoteForm'
import { daysAgo, formatDuration, formatWeight, toDisplayWeight, toKg, weightUnit } from '../units'

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

// Seconds since the session started, updated every second
function useElapsed(startedAt) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!startedAt) return undefined
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [startedAt])
  if (!startedAt) return 0
  return Math.max(0, Math.floor((now - new Date(startedAt).getTime()) / 1000))
}

// ---------- One logged set, with inline edit ----------
function SetRow({ set, user, onChange, onError }) {
  const [editing, setEditing] = useState(false)
  const [weight, setWeight] = useState('')
  const [reps, setReps] = useState('')
  const [busy, setBusy] = useState(false)

  function startEdit() {
    setWeight(String(toDisplayWeight(set.weight_kg, user)))
    setReps(String(set.reps))
    setEditing(true)
  }

  async function save() {
    setBusy(true)
    try {
      await api.updateSet(set.set_id, { weight_kg: toKg(weight || 0, user), reps: Number(reps) })
      setEditing(false)
      await onChange()
    } catch (e) {
      onError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    try {
      await api.deleteSet(set.set_id)
      await onChange()
    } catch (e) {
      onError(e.message)
      setBusy(false)
    }
  }

  if (editing) {
    return (
      <tr>
        <td>{set.set_number}</td>
        <td>
          <input type="number" min="0" step="0.5" value={weight} onChange={(e) => setWeight(e.target.value)} />
        </td>
        <td>
          <input type="number" min="1" step="1" value={reps} onChange={(e) => setReps(e.target.value)} />
        </td>
        <td className="actions">
          <button className="primary" onClick={save} disabled={busy || !(Number(reps) > 0)}>
            Save
          </button>
          <button onClick={() => setEditing(false)} disabled={busy}>
            Cancel
          </button>
        </td>
      </tr>
    )
  }

  return (
    <tr>
      <td>{set.set_number}</td>
      <td>{formatWeight(set.weight_kg, user)}</td>
      <td>{set.reps}</td>
      <td className="actions">
        <button onClick={startEdit} disabled={busy}>
          Edit
        </button>
        <button className="danger" onClick={remove} disabled={busy}>
          Delete
        </button>
      </td>
    </tr>
  )
}

// ---------- One exercise with its sets and an "add set" row ----------
function ExerciseBlock({ block, user, sessionId, onChange, onError }) {
  const lastSet = block.sets[block.sets.length - 1]
  const [weight, setWeight] = useState(lastSet ? String(toDisplayWeight(lastSet.weight_kg, user)) : '')
  const [reps, setReps] = useState(lastSet ? String(lastSet.reps) : block.target_reps ? String(block.target_reps) : '')
  const [busy, setBusy] = useState(false)
  const isBodyweight = block.category === 'bodyweight'
  const unit = weightUnit(user)

  async function addSet(e) {
    e.preventDefault()
    setBusy(true)
    try {
      await api.addSet(sessionId, {
        exercise_id: block.exercise_id,
        weight_kg: toKg(weight || 0, user),
        reps: Number(reps),
      })
      await onChange()
    } catch (err) {
      onError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const done = block.sets.length
  const target = block.target_sets

  return (
    <div className="card exercise-block">
      <div className="row">
        <h3>{block.name}</h3>
        <span className="muted small">{CATEGORY_LABELS[block.category]}</span>
        <span className="spacer" />
        {target ? (
          <span className={`badge ${done >= target ? 'badge-good' : ''}`}>
            {done} / {target} sets · target {block.target_reps} reps
          </span>
        ) : (
          <span className="badge">{done} {done === 1 ? 'set' : 'sets'} · not in plan</span>
        )}
      </div>

      <table className="set-table">
        <thead>
          <tr>
            <th>Set</th>
            <th>{isBodyweight ? `Added weight (${unit})` : `Weight (${unit})`}</th>
            <th>Reps</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {block.sets.map((s) => (
            <SetRow key={s.set_id} set={s} user={user} onChange={onChange} onError={onError} />
          ))}
        </tbody>
      </table>

      <form className="row add-set" onSubmit={addSet}>
        <label>
          {isBodyweight ? `Added ${unit}` : unit}
          <input
            type="number"
            min="0"
            step="0.5"
            placeholder={isBodyweight ? '0' : ''}
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
          />
        </label>
        <label>
          Reps
          <input type="number" min="1" step="1" value={reps} onChange={(e) => setReps(e.target.value)} />
        </label>
        <button className="primary" type="submit" disabled={busy || !(Number(reps) > 0)}>
          Add set {done + 1}
        </button>
      </form>
    </div>
  )
}

// What the plan would look like if saved from this session:
// exercises in the order first done, with set count and average reps
function planFromSession(session) {
  const rows = []
  for (const s of session.sets) {
    let row = rows.find((r) => r.exercise_id === s.exercise_id)
    if (!row) {
      row = { exercise_id: s.exercise_id, name: s.exercise_name, sets: 0, totalReps: 0 }
      rows.push(row)
    }
    row.sets += 1
    row.totalReps += s.reps
  }
  return rows.map((r) => ({ ...r, reps: Math.round(r.totalReps / r.sets) }))
}

// ---------- After stopping: ask about the plan ----------
function PlanStep({ session, plan, stopResult, onDone, onError }) {
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const preview = planFromSession(session)
  const previewList = (
    <ol className="plan-preview">
      {preview.map((r) => (
        <li key={r.exercise_id}>
          {r.name} <span className="muted">{r.sets} x {r.reps}</span>
        </li>
      ))}
    </ol>
  )

  async function save(body) {
    setBusy(true)
    try {
      await api.saveSessionAsPlan(session.session_id, body)
      onDone(body.plan_id ? `Updated plan "${plan.name}".` : `Saved new plan "${body.name}".`)
    } catch (e) {
      onError(e.message)
      setBusy(false)
    }
  }

  if (stopResult.plan_id) {
    return (
      <div className="card">
        <h2>Update your plan?</h2>
        <p>
          Today's workout was different from <strong>{plan?.name}</strong>. Updating replaces the plan's
          exercises with today's:
        </p>
        {previewList}
        <div className="row">
          <button className="primary" disabled={busy} onClick={() => save({ plan_id: stopResult.plan_id })}>
            Update plan
          </button>
          <button disabled={busy} onClick={() => onDone(null)}>
            Keep plan as is
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="card">
      <h2>Save as a plan?</h2>
      <p>This workout did not use a plan. You can save it as a new plan to reuse later:</p>
      {previewList}
      <div className="row">
        <input placeholder="Plan name" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="primary" disabled={busy || !name.trim()} onClick={() => save({ name: name.trim() })}>
          Save as plan
        </button>
        <button disabled={busy} onClick={() => onDone(null)}>
          Skip
        </button>
      </div>
    </div>
  )
}

// ---------- The page ----------
export default function LogSession() {
  const { user } = useUser()
  const [phase, setPhase] = useState('loading') // loading, idle, running, finished
  const [plans, setPlans] = useState([])
  const [selectedPlanId, setSelectedPlanId] = useState('')
  const [previewPlan, setPreviewPlan] = useState(null)
  const [session, setSession] = useState(null)
  const [plan, setPlan] = useState(null)
  const [addedExercises, setAddedExercises] = useState([])
  const [showPicker, setShowPicker] = useState(false)
  const [confirmDiscard, setConfirmDiscard] = useState(false)
  const [stopResult, setStopResult] = useState(null)
  const [finishStep, setFinishStep] = useState(null) // plan, note, done
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const elapsed = useElapsed(phase === 'running' ? session?.started_at : null)

  const loadSession = useCallback(async (sessionId) => {
    const s = await api.getSession(sessionId)
    setSession(s)
    setPlan(s.plan_id ? await api.getPlan(s.plan_id) : null)
    return s
  }, [])

  // On page load or user change: resume a running session, or show the start screen
  useEffect(() => {
    if (!user) return
    let cancelled = false
    setPhase('loading')
    setError(null)
    setMessage(null)
    setSession(null)
    setPlan(null)
    setAddedExercises([])
    setSelectedPlanId('')
    ;(async () => {
      try {
        const [recent, userPlans] = await Promise.all([
          api.getSessions(user.user_id, { start: daysAgo(2) }),
          api.getPlans(user.user_id),
        ])
        if (cancelled) return
        setPlans(userPlans)
        const running = recent.find((s) => s.duration_sec === null)
        if (running) {
          await loadSession(running.session_id)
          if (!cancelled) setPhase('running')
        } else {
          setPhase('idle')
        }
      } catch (e) {
        if (!cancelled) setError(e.message)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [user, loadSession])

  // Show the chosen plan's exercises before starting
  useEffect(() => {
    if (!selectedPlanId) {
      setPreviewPlan(null)
      return
    }
    api.getPlan(Number(selectedPlanId)).then(setPreviewPlan).catch((e) => setError(e.message))
  }, [selectedPlanId])

  // Build one block per exercise: plan exercises first, then extras in the order done
  const blocks = useMemo(() => {
    if (!session) return []
    const byExercise = new Map()
    for (const s of session.sets) {
      if (!byExercise.has(s.exercise_id)) {
        byExercise.set(s.exercise_id, { exercise_id: s.exercise_id, name: s.exercise_name, category: s.category, sets: [] })
      }
      byExercise.get(s.exercise_id).sets.push(s)
    }
    const result = []
    for (const pe of plan?.exercises ?? []) {
      const logged = byExercise.get(pe.exercise_id)
      result.push({
        exercise_id: pe.exercise_id,
        name: pe.name,
        category: pe.category,
        target_sets: pe.target_sets,
        target_reps: pe.target_reps,
        sets: logged ? logged.sets : [],
      })
      byExercise.delete(pe.exercise_id)
    }
    result.push(...byExercise.values())
    for (const ex of addedExercises) {
      if (!result.some((b) => b.exercise_id === ex.exercise_id)) result.push({ ...ex, sets: [] })
    }
    return result
  }, [session, plan, addedExercises])

  const refresh = useCallback(async () => {
    setError(null)
    await loadSession(session.session_id)
  }, [loadSession, session])

  async function handleStart() {
    setBusy(true)
    setError(null)
    try {
      const { session_id } = await api.startSession(user.user_id, selectedPlanId ? Number(selectedPlanId) : null)
      await loadSession(session_id)
      setAddedExercises([])
      setPhase('running')
    } catch (e) {
      if (e.status === 409 && e.data?.session_id) {
        // A session is already running: open it
        await loadSession(e.data.session_id)
        setPhase('running')
      } else {
        setError(e.message)
      }
    } finally {
      setBusy(false)
    }
  }

  async function handleStop() {
    setBusy(true)
    setError(null)
    try {
      const result = await api.stopSession(session.session_id)
      const s = await loadSession(session.session_id)
      setStopResult(result)
      setPhase('finished')
      const askAboutPlan = result.plan_id ? result.plan_changed : s.sets.length > 0
      setFinishStep(askAboutPlan ? 'plan' : 'note')
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function handleDiscard() {
    setBusy(true)
    try {
      await api.deleteSession(session.session_id)
      setSession(null)
      setPlan(null)
      setConfirmDiscard(false)
      setMessage('Session discarded.')
      setPhase('idle')
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  function startOver() {
    setSession(null)
    setPlan(null)
    setStopResult(null)
    setFinishStep(null)
    setMessage(null)
    setAddedExercises([])
    setSelectedPlanId('')
    api.getPlans(user.user_id).then(setPlans).catch(() => {})
    setPhase('idle')
  }

  if (!user) return <p className="muted">Pick a user first.</p>

  return (
    <section>
      <h1>Log Session</h1>
      {error && <div className="message message-error">{error}</div>}
      {message && <div className="message message-ok">{message}</div>}

      {phase === 'loading' && !error && <p className="muted">Loading...</p>}

      {/* ---------- Start screen ---------- */}
      {phase === 'idle' && (
        <div className="card">
          <h2>Start a workout</h2>
          <div className="row">
            <label>
              Plan
              <select value={selectedPlanId} onChange={(e) => setSelectedPlanId(e.target.value)}>
                <option value="">No plan</option>
                {plans.map((p) => (
                  <option key={p.plan_id} value={p.plan_id}>
                    {p.name} ({p.exercise_count} exercises)
                  </option>
                ))}
              </select>
            </label>
            <button className="primary big" onClick={handleStart} disabled={busy}>
              Start timer
            </button>
          </div>
          {previewPlan && (
            <ol className="plan-preview">
              {previewPlan.exercises.map((ex) => (
                <li key={ex.plan_exercise_id}>
                  {ex.name} <span className="muted">
                    {ex.target_sets} x {ex.target_reps}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}

      {/* ---------- Running session ---------- */}
      {phase === 'running' && session && (
        <>
          <div className="card session-bar">
            <div>
              <div className="muted small">{plan ? plan.name : 'No plan'}</div>
              <div className="timer">{formatDuration(elapsed)}</div>
            </div>
            <span className="spacer" />
            <button onClick={() => setShowPicker((v) => !v)}>{showPicker ? 'Hide picker' : 'Add exercise'}</button>
            <button className="primary big" onClick={handleStop} disabled={busy}>
              Stop and finish
            </button>
            {confirmDiscard ? (
              <span className="row">
                <span className="small">Delete this session?</span>
                <button className="danger" onClick={handleDiscard} disabled={busy}>
                  Yes, delete
                </button>
                <button onClick={() => setConfirmDiscard(false)}>No</button>
              </span>
            ) : (
              <button className="danger" onClick={() => setConfirmDiscard(true)}>
                Discard
              </button>
            )}
          </div>

          {showPicker && (
            <ExercisePicker
              excludeIds={blocks.map((b) => b.exercise_id)}
              onClose={() => setShowPicker(false)}
              onPick={(ex) => {
                setAddedExercises((list) => [...list, ex])
                setShowPicker(false)
              }}
            />
          )}

          {blocks.length === 0 && <p className="muted">No exercises yet. Use "Add exercise" to pick one.</p>}
          {blocks.map((block) => (
            <ExerciseBlock
              key={block.exercise_id}
              block={block}
              user={user}
              sessionId={session.session_id}
              onChange={refresh}
              onError={setError}
            />
          ))}
        </>
      )}

      {/* ---------- Finished ---------- */}
      {phase === 'finished' && session && (
        <>
          <div className="card">
            <h2>Workout finished</h2>
            <p>
              {formatDuration(stopResult?.duration_sec)} · {plural(session.sets.length, 'set')} ·{' '}
              {plural(new Set(session.sets.map((s) => s.exercise_id)).size, 'exercise')}
            </p>
          </div>

          {finishStep === 'plan' && (
            <PlanStep
              session={session}
              plan={plan}
              stopResult={stopResult}
              onError={setError}
              onDone={(msg) => {
                setMessage(msg)
                setFinishStep('note')
              }}
            />
          )}

          {finishStep === 'note' && (
            <div className="card">
              <h2>How did it go?</h2>
              <NoteForm
                sessionId={session.session_id}
                onSaved={() => {
                  setMessage('Note saved.')
                  setFinishStep('done')
                }}
                onCancel={() => setFinishStep('done')}
              />
            </div>
          )}

          {finishStep === 'done' && (
            <div className="row">
              <Link to="/history">
                <button>View history</button>
              </Link>
              <button className="primary" onClick={startOver}>
                Start another workout
              </button>
            </div>
          )}
        </>
      )}
    </section>
  )
}
