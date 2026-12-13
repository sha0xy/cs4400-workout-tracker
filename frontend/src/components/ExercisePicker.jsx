// ------------------------------------------------------------
// ExercisePicker: search exercises by name and category, then
// pick one. Calls GET /api/exercises as the user types.
// ------------------------------------------------------------
import { useEffect, useState } from 'react'
import { searchExercises } from '../api'

export const CATEGORY_LABELS = {
  machine: 'Machine',
  free_weight: 'Free weight',
  bodyweight: 'Bodyweight',
}

export default function ExercisePicker({ onPick, excludeIds = [], onClose }) {
  const [name, setName] = useState('')
  const [category, setCategory] = useState('')
  const [results, setResults] = useState([])
  const [error, setError] = useState(null)

  // Wait 250 ms after the last key press before searching
  useEffect(() => {
    const timer = setTimeout(() => {
      searchExercises({ name, category })
        .then((list) => {
          setResults(list)
          setError(null)
        })
        .catch((e) => setError(e.message))
    }, 250)
    return () => clearTimeout(timer)
  }, [name, category])

  const shown = results.filter((ex) => !excludeIds.includes(ex.exercise_id))

  return (
    <div className="card picker">
      <div className="row">
        <input
          autoFocus
          placeholder="Search exercises"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <select value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <span className="muted small">{shown.length} found</span>
        <span className="spacer" />
        {onClose && <button onClick={onClose}>Close</button>}
      </div>
      {error && <p className="error-text">{error}</p>}
      <ul className="picker-list">
        {shown.map((ex) => (
          <li key={ex.exercise_id}>
            <button className="link-button" onClick={() => onPick(ex)}>
              {ex.name}
            </button>
            <span className="muted small">{CATEGORY_LABELS[ex.category]}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
