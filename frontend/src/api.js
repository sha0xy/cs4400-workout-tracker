// ------------------------------------------------------------
// api.js: one function per backend route.
// Pages call these instead of using fetch directly.
// Every function returns the parsed JSON, or throws an Error
// with the backend's error message.
// All weights sent to the backend are in kg (see units.js).
// ------------------------------------------------------------

const BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:5001/api'

// Build "?a=1&b=2", skipping empty values
function queryString(params = {}) {
  const pairs = Object.entries(params).filter(
    ([, value]) => value !== undefined && value !== null && value !== '',
  )
  if (pairs.length === 0) return ''
  return '?' + new URLSearchParams(pairs).toString()
}

async function request(method, path, { params, body } = {}) {
  const options = { method, headers: {} }
  if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(body)
  }

  let response
  try {
    response = await fetch(BASE_URL + path + queryString(params), options)
  } catch {
    throw new Error('Cannot reach the backend. Is Flask running on port 5001?')
  }

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error(data?.error || `Request failed (${response.status})`)
    error.status = response.status
    error.data = data
    throw error
  }
  return data
}

const get = (path, params) => request('GET', path, { params })
const post = (path, body) => request('POST', path, { body })
const put = (path, body) => request('PUT', path, { body })
const del = (path, params) => request('DELETE', path, { params })

// Health and users
export const getHealth = () => get('/health')
export const getUsers = () => get('/users')

// Exercises: { name, category }
export const searchExercises = (filters) => get('/exercises', filters)

// Plans
export const getPlans = (userId) => get('/plans', { user_id: userId })
export const getPlan = (planId) => get(`/plans/${planId}`)
export const createPlan = (plan) => post('/plans', plan)
export const updatePlan = (planId, changes) => put(`/plans/${planId}`, changes)
export const deletePlan = (planId) => del(`/plans/${planId}`)

// Sessions: range is { start, end } as YYYY-MM-DD
export const getSessions = (userId, range = {}) => get('/sessions', { user_id: userId, ...range })
export const getSession = (sessionId) => get(`/sessions/${sessionId}`)
// Returns { running: session or null, auto_closed: count }. Also closes forgotten sessions.
export const getRunningSession = (userId) => get('/sessions/running', { user_id: userId })
export const startSession = (userId, planId = null) => post('/sessions', { user_id: userId, plan_id: planId })
export const stopSession = (sessionId) => post(`/sessions/${sessionId}/stop`)
export const updateSession = (sessionId, changes) => put(`/sessions/${sessionId}`, changes)
export const deleteSession = (sessionId) => del(`/sessions/${sessionId}`)
// body is { name } for a new plan, or { plan_id } to update a plan
export const saveSessionAsPlan = (sessionId, body) => post(`/sessions/${sessionId}/save-as-plan`, body)

// Sets
export const addSet = (sessionId, set) => post(`/sessions/${sessionId}/sets`, set)
export const updateSet = (setId, changes) => put(`/sets/${setId}`, changes)
export const deleteSet = (setId) => del(`/sets/${setId}`)

// Body metrics (MongoDB)
export const getMetrics = (userId, range = {}) => get('/metrics', { user_id: userId, ...range })
export const getLatestMetric = (userId, date) => get('/metrics/latest', { user_id: userId, date })
export const logMetric = (entry) => post('/metrics', entry)
export const deleteMetric = (userId, date) => del('/metrics', { user_id: userId, date })

// Workout notes (MongoDB)
export const getNotes = (userId, options = {}) => get('/notes', { user_id: userId, ...options })
export const saveNote = (sessionId, note) => put(`/sessions/${sessionId}/note`, note)
export const deleteNote = (sessionId) => del(`/sessions/${sessionId}/note`)

// Summaries
export const getVolumeSummary = (userId, period, range = {}) =>
  get('/summary/volume', { user_id: userId, period, ...range })
export const getPersonalBests = (userId) => get('/summary/prs', { user_id: userId })
export const getMuscleMap = (userId, range = {}) => get('/summary/muscles', { user_id: userId, ...range })
export const getMuscleSessions = (muscleId, userId, options = {}) =>
  get(`/muscles/${muscleId}/sessions`, { user_id: userId, ...options })
