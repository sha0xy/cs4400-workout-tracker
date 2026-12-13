// ------------------------------------------------------------
// units.js: convert between stored units and display units.
// The database always stores kg and cm.
// Imperial users see lb and inches.
// ------------------------------------------------------------

const KG_PER_LB = 0.45359237
const CM_PER_IN = 2.54

export const isImperial = (user) => user?.unit_system === 'imperial'

// ---------- Weight ----------
export const weightUnit = (user) => (isImperial(user) ? 'lb' : 'kg')

// kg from the database -> number to show
export function toDisplayWeight(kg, user) {
  if (kg === null || kg === undefined) return null
  const value = isImperial(user) ? kg / KG_PER_LB : kg
  return Math.round(value * 10) / 10
}

// number the user typed -> kg for the database
export function toKg(value, user) {
  const n = Number(value)
  const kg = isImperial(user) ? n * KG_PER_LB : n
  return Math.round(kg * 100) / 100
}

export function formatWeight(kg, user) {
  if (kg === null || kg === undefined) return '-'
  return `${toDisplayWeight(kg, user)} ${weightUnit(user)}`
}

// Big totals like volume: no decimals, with commas
export function formatVolume(kg, user) {
  if (kg === null || kg === undefined) return '-'
  const value = isImperial(user) ? kg / KG_PER_LB : kg
  return `${Math.round(value).toLocaleString()} ${weightUnit(user)}`
}

// ---------- Length (height, waist) ----------
export const lengthUnit = (user) => (isImperial(user) ? 'in' : 'cm')

export function toDisplayLength(cm, user) {
  if (cm === null || cm === undefined) return null
  const value = isImperial(user) ? cm / CM_PER_IN : cm
  return Math.round(value * 10) / 10
}

export function toCm(value, user) {
  const n = Number(value)
  const cm = isImperial(user) ? n * CM_PER_IN : n
  return Math.round(cm * 10) / 10
}

export function formatLength(cm, user) {
  if (cm === null || cm === undefined) return '-'
  return `${toDisplayLength(cm, user)} ${lengthUnit(user)}`
}

// Height reads better as 5' 5" for imperial users
export function formatHeight(cm, user) {
  if (cm === null || cm === undefined) return '-'
  if (!isImperial(user)) return `${cm} cm`
  const totalInches = Math.round(cm / CM_PER_IN)
  return `${Math.floor(totalInches / 12)}' ${totalInches % 12}"`
}

// ---------- Time and dates ----------
export function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return 'In progress'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  if (h > 0) return `${h}h ${String(m).padStart(2, '0')}m`
  if (m > 0) return `${m}m ${String(s).padStart(2, '0')}s`
  return `${s}s`
}

// "2026-12-12T18:30:00" -> "Sat, Dec 12, 2026"
export function formatDate(isoText) {
  if (!isoText) return '-'
  const d = new Date(isoText.length === 10 ? isoText + 'T00:00:00' : isoText)
  return d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })
}

export function formatTime(isoText) {
  if (!isoText) return ''
  return new Date(isoText).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
}

// Date object -> "YYYY-MM-DD" in local time
export function toDateInput(d) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

// "YYYY-MM-DD" for N days ago (0 = today)
export function daysAgo(n) {
  const d = new Date()
  d.setDate(d.getDate() - n)
  return toDateInput(d)
}
