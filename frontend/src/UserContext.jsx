// ------------------------------------------------------------
// UserContext: which user is picked in the user picker.
// Any page can call useUser() to get the current user.
// The choice is remembered in the browser (localStorage), so a
// page refresh keeps the same user.
// ------------------------------------------------------------
import { createContext, useContext, useEffect, useState } from 'react'
import { getUsers } from './api'

const UserContext = createContext(null)
const STORAGE_KEY = 'workout-tracker-user-id'

function readSavedUserId() {
  try {
    return Number(localStorage.getItem(STORAGE_KEY)) || null
  } catch {
    return null
  }
}

export function UserProvider({ children }) {
  const [users, setUsers] = useState([])
  const [userId, setUserId] = useState(readSavedUserId)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getUsers()
      .then((list) => {
        setUsers(list)
        // Pick the first user if nothing saved, or the saved user is gone
        setUserId((current) =>
          list.some((u) => u.user_id === current) ? current : list[0]?.user_id ?? null,
        )
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    try {
      if (userId) localStorage.setItem(STORAGE_KEY, String(userId))
    } catch {
      // Storage can be blocked. The app still works, it just forgets on refresh.
    }
  }, [userId])

  const user = users.find((u) => u.user_id === userId) || null

  return (
    <UserContext.Provider value={{ users, user, setUserId, loading, error }}>
      {children}
    </UserContext.Provider>
  )
}

export function useUser() {
  return useContext(UserContext)
}
