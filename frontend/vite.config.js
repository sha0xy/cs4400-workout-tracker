import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The Flask backend only allows requests from port 5173 (see CORS in backend/app.py),
// so strictPort stops Vite from quietly moving to another port.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
})
