/// <reference types="vitest/config" />
// Configuration de Vite (serveur de développement + compilation) et de Vitest (tests).
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Adresse de l'API FastAPI (backend). Modifiable : AGENTFLOW_API=http://... npm run dev
const API = process.env.AGENTFLOW_API ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Proxy : le navigateur appelle /api/... sur le même serveur que la page (pas de souci CORS),
    // Vite transmet à FastAPI en retirant le préfixe /api. Le flux SSE passe aussi par là.
    proxy: {
      '/api': { target: API, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, '') },
    },
  },
  test: { environment: 'node' },
})
