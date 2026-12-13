// Temporary page used until each real page is built
import { useUser } from '../UserContext'

export default function Placeholder({ title }) {
  const { user } = useUser()
  return (
    <section>
      <h1>{title}</h1>
      <p className="muted">
        Coming soon. Current user: <strong>{user ? user.name : 'none'}</strong>
      </p>
    </section>
  )
}
