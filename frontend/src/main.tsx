// Point d'entrée React : monte le composant <App /> dans la page (div#root de index.html).
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@xyflow/react/dist/style.css' // styles de base de React Flow (canevas, poignées, liens)
import './index.css' // Tailwind + nos quelques styles
import App from './App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
