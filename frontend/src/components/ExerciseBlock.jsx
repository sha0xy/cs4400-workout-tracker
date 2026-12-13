// ------------------------------------------------------------
// ExerciseBlock: one exercise card with its sets (edit, delete)
// and an "add set" row. Used by Log Session and History.
// A block is { exercise_id, name, category, sets, target_sets?, target_reps?, notInPlan? }.
// ------------------------------------------------------------
import { useState } from 'react'
import * as api from '../api'
import { CATEGORY_LABELS } from './ExercisePicker'
import { formatWeight, toDisplayWeight, toKg, weightUnit } from '../units'

// Group a session's sets into blocks, in the order exercises were first done
export function blocksFromSets(sets) {
  const blocks = []
  for (const s of sets) {
    let block = blocks.find((b) => b.exercise_id === s.exercise_id)
    if (!block) {
      block = { exercise_id: s.exercise_id, name: s.exercise_name, category: s.category, sets: [] }
      blocks.push(block)
    }
    block.sets.push(s)
  }
  return blocks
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
export default function ExerciseBlock({ block, user, sessionId, onChange, onError }) {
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
          <span className="badge">
            {done} {done === 1 ? 'set' : 'sets'}
            {block.notInPlan ? ' · not in plan' : ''}
          </span>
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
