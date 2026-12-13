// ------------------------------------------------------------
// Plans page
// Left: the user's plans      GET    /api/plans?user_id=
// Right: plan editor          GET    /api/plans/:id
//   - rename, reorder, add, remove exercises, set target sets x reps
//   - create                  POST   /api/plans
//   - save changes            PUT    /api/plans/:id  (replaces the exercise list)
//   - delete                  DELETE /api/plans/:id  (past sessions are kept)
//   - start a workout with it (opens Log Session with the plan picked)
// ------------------------------------------------------------
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../api'
import { useUser } from '../UserContext'
import ExercisePicker, { CATEGORY_LABELS } from '../components/ExercisePicker'
import { formatDate } from '../units'

const NEW_PLAN = 'new'

// Turn a plan from the API into an editable copy
function toDraft(plan) {
  return {
    name: plan.name,
    exercises: plan.exercises.map((e) => ({
      exercise_id: e.exercise_id,
      name: e.name,
      category: e.category,
      target_sets: String(e.target_sets),
      target_reps: String(e.target_reps),
    })),
  }
}

const isPositiveWhole = (text) => /^\d+$/.test(text) && Number(text) > 0

function PlanEditor({ planId, user, onSaved, onDeleted }) {
  const isNew = planId === NEW_PLAN
  const [original, setOriginal] = useState(null)
  const [draft, setDraft] = useState(null)
  const [showPicker, setShowPicker] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  useEffect(() => {
    setError(null)
    setMessage(null)
    setConfirmDelete(false)
    setShowPicker(false)
    if (isNew) {
      const empty = { name: '', exercises: [] }
      setOriginal(empty)
      setDraft(empty)
      setShowPicker(true)
      return
    }
    setDraft(null)
    api
      .getPlan(planId)
      .then((plan) => {
        const d = toDraft(plan)
        setOriginal(d)
        setDraft(d)
      })
      .catch((e) => setError(e.message))
  }, [planId, isNew])

  if (!draft) return <div className="card">{error ? <p className="error-text">{error}</p> : <p className="muted">Loading...</p>}</div>

  const changed = JSON.stringify(draft) !== JSON.stringify(original)

  // Small helpers to update the draft without changing it in place
  const setName = (name) => setDraft({ ...draft, name })
  const updateRow = (i, field, value) =>
    setDraft({ ...draft, exercises: draft.exercises.map((e, j) => (j === i ? { ...e, [field]: value } : e)) })
  const removeRow = (i) => setDraft({ ...draft, exercises: draft.exercises.filter((_, j) => j !== i) })
  const moveRow = (i, step) => {
    const list = [...draft.exercises]
    const [row] = list.splice(i, 1)
    list.splice(i + step, 0, row)
    setDraft({ ...draft, exercises: list })
  }
  const addExercise = (ex) =>
    setDraft({
      ...draft,
      exercises: [
        ...draft.exercises,
        { exercise_id: ex.exercise_id, name: ex.name, category: ex.category, target_sets: '3', target_reps: '10' },
      ],
    })

  function problem() {
    if (!draft.name.trim()) return 'Give the plan a name.'
    if (draft.exercises.length === 0) return 'Add at least one exercise.'
    const bad = draft.exercises.find((e) => !isPositiveWhole(e.target_sets) || !isPositiveWhole(e.target_reps))
    if (bad) return `${bad.name}: sets and reps must be whole numbers above 0.`
    return null
  }

  async function save() {
    const issue = problem()
    if (issue) {
      setError(issue)
      return
    }
    const body = {
      name: draft.name.trim(),
      exercises: draft.exercises.map((e) => ({
        exercise_id: e.exercise_id,
        target_sets: Number(e.target_sets),
        target_reps: Number(e.target_reps),
      })),
    }
    setBusy(true)
    setError(null)
    try {
      if (isNew) {
        const { plan_id } = await api.createPlan({ user_id: user.user_id, ...body })
        onSaved(plan_id, `Created "${body.name}".`)
      } else {
        await api.updatePlan(planId, body)
        setOriginal({ ...draft, name: body.name })
        setDraft({ ...draft, name: body.name })
        setMessage('Plan saved.')
        onSaved(planId, null)
      }
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    try {
      await api.deletePlan(planId)
      onDeleted(`Deleted "${original.name}". Past workouts that used it are kept and now show "No plan".`)
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  return (
    <div className="card detail">
      <div className="row">
        <label className="grow">
          Plan name
          <input value={draft.name} onChange={(e) => setName(e.target.value)} placeholder="Push day" maxLength={100} />
        </label>
        <span className="spacer" />
        {!isNew && (
          <Link to={`/log?plan=${planId}`}>
            <button disabled={changed} title={changed ? 'Save your changes first' : ''}>
              Start workout
            </button>
          </Link>
        )}
        {!isNew &&
          (confirmDelete ? (
            <span className="row">
              <span className="small">Delete this plan?</span>
              <button className="danger" onClick={remove} disabled={busy}>
                Yes, delete
              </button>
              <button onClick={() => setConfirmDelete(false)}>No</button>
            </span>
          ) : (
            <button className="danger" onClick={() => setConfirmDelete(true)}>
              Delete plan
            </button>
          ))}
      </div>

      {error && <div className="message message-error">{error}</div>}
      {message && !changed && <div className="message message-ok">{message}</div>}

      <h3 className="section-title">Exercises</h3>
      {draft.exercises.length === 0 && <p className="muted">No exercises yet. Add some below.</p>}
      {draft.exercises.length > 0 && (
        <table className="plan-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Exercise</th>
              <th>Sets</th>
              <th>Reps</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {draft.exercises.map((e, i) => (
              <tr key={e.exercise_id}>
                <td>{i + 1}</td>
                <td>
                  {e.name} <span className="muted small">{CATEGORY_LABELS[e.category]}</span>
                </td>
                <td>
                  <input type="number" min="1" step="1" value={e.target_sets} onChange={(ev) => updateRow(i, 'target_sets', ev.target.value)} />
                </td>
                <td>
                  <input type="number" min="1" step="1" value={e.target_reps} onChange={(ev) => updateRow(i, 'target_reps', ev.target.value)} />
                </td>
                <td className="actions">
                  <button onClick={() => moveRow(i, -1)} disabled={i === 0} aria-label={`Move ${e.name} up`}>
                    Up
                  </button>
                  <button onClick={() => moveRow(i, 1)} disabled={i === draft.exercises.length - 1} aria-label={`Move ${e.name} down`}>
                    Down
                  </button>
                  <button className="danger" onClick={() => removeRow(i)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {showPicker ? (
        <ExercisePicker
          excludeIds={draft.exercises.map((e) => e.exercise_id)}
          onPick={addExercise}
          onClose={() => setShowPicker(false)}
        />
      ) : (
        <button onClick={() => setShowPicker(true)}>Add exercise</button>
      )}

      <div className="row save-row">
        <button className="primary big" onClick={save} disabled={busy || (!isNew && !changed)}>
          {isNew ? 'Create plan' : 'Save changes'}
        </button>
        {!isNew && changed && (
          <button onClick={() => setDraft(original)} disabled={busy}>
            Undo changes
          </button>
        )}
        {changed && <span className="muted small">You have unsaved changes.</span>}
      </div>
    </div>
  )
}

export default function Plans() {
  const { user } = useUser()
  const [plans, setPlans] = useState([])
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  const loadPlans = useCallback(async () => {
    if (!user) return
    try {
      setPlans(await api.getPlans(user.user_id))
      setError(null)
    } catch (e) {
      setError(e.message)
    }
  }, [user])

  useEffect(() => {
    setSelected(null)
    setMessage(null)
    loadPlans()
  }, [loadPlans])

  if (!user) return <p className="muted">Pick a user first.</p>

  return (
    <section>
      <h1>Plans</h1>
      {error && <div className="message message-error">{error}</div>}
      {message && <div className="message message-ok">{message}</div>}

      <div className="plans-layout">
        <div className="card plan-list">
          <div className="row">
            <h2>{user.name.split(' ')[0]}'s plans</h2>
            <span className="spacer" />
            <button
              className={selected === NEW_PLAN ? 'selected' : 'primary'}
              onClick={() => {
                setSelected(NEW_PLAN)
                setMessage(null)
              }}
            >
              New plan
            </button>
          </div>
          {plans.length === 0 && <p className="muted">No plans yet.</p>}
          <ul>
            {plans.map((p) => (
              <li key={p.plan_id}>
                <button
                  className={`plan-item ${selected === p.plan_id ? 'open' : ''}`}
                  onClick={() => {
                    setSelected(p.plan_id)
                    setMessage(null)
                  }}
                >
                  <strong>{p.name}</strong>
                  <span className="muted small">
                    {p.exercise_count} {p.exercise_count === 1 ? 'exercise' : 'exercises'} ·{' '}
                    {p.last_used ? `last done ${formatDate(p.last_used)}` : 'never done'}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div className="plan-editor">
          {selected === null ? (
            <div className="card">
              <p className="muted">Pick a plan to edit it, or make a new one.</p>
            </div>
          ) : (
            <PlanEditor
              key={selected}
              planId={selected}
              user={user}
              onSaved={(planId, msg) => {
                if (msg) setMessage(msg)
                setSelected(planId)
                loadPlans()
              }}
              onDeleted={(msg) => {
                setMessage(msg)
                setSelected(null)
                loadPlans()
              }}
            />
          )}
        </div>
      </div>
    </section>
  )
}
