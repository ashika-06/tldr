import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { DocProvider } from './context/DocContext.jsx'
import './index.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <DocProvider>
      <App />
    </DocProvider>
  </StrictMode>,
)
