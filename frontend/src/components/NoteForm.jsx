// ------------------------------------------------------------
// NoteForm: feeling and soreness (1 to 5), text, and tags for a
// session. Saves to MongoDB with PUT /api/sessions/:id/note.
// Used after a session ends and on the History page.
// ------------------------------------------------------------
import { useState } from 'react'
import { saveNote } from '../api'

const FEELING_LABELS = ['', 'Awful', 'Bad', 'Okay', 'Good', 'Great']
const SORENESS_LABELS = ['', 'None', 'Light', 'Some', 'Sore', 'Very sore']

function Scale({ label, value, onChange, labels }) {
  return (
    <div className="scale">
      <span className="small muted">{label}</span>
      <div className="row">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            className={value === n ? 'selected' : ''}
            onClick={() => onChange(n)}
            title={labels[n]}
          >
            {n}
          </button>
        ))}
        <span className="small muted">{value ? labels[value] : ''}</span>
      </div>
    </div>
  )
}

export default function NoteForm({ sessionId, initial, onSaved, onCancel }) {
  const [feeling, setFeeling] = useState(initial?.feeling ?? null)
  const [soreness, setSoreness] = useState(initial?.soreness ?? null)
  const [text, setText] = useState(initial?.text ?? '')
  const [tags, setTags] = useState((initial?.tags ?? []).join(', '))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSave(e) {
    e.preventDefault()
    if (!feeling || !soreness) {
      setError('Pick a feeling and a soreness level.')
      return
    }
    const tagList = tags
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)
    setSaving(true)
    setError(null)
    try {
      const note = await saveNote(sessionId, {
        feeling,
        soreness,
        text,
        tags: tagList.length ? tagList : undefined,
      })
      onSaved?.(note)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="note-form" onSubmit={handleSave}>
      <Scale label="How did you feel?" value={feeling} onChange={setFeeling} labels={FEELING_LABELS} />
      <Scale label="How sore are you?" value={soreness} onChange={setSoreness} labels={SORENESS_LABELS} />
      <label>
        Notes
        <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} />
      </label>
      <label>
        Tags (comma separated)
        <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="new pr, short on time" />
      </label>
      {error && <p className="error-text">{error}</p>}
      <div className="row">
        <button className="primary" type="submit" disabled={saving}>
          {saving ? 'Saving...' : 'Save note'}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel}>
            Skip
          </button>
        )}
      </div>
    </form>
  )
}
