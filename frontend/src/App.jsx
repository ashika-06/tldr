import { useCallback, useEffect, useState } from 'react'
import { getHealth } from './api.js'
import PdfPane from './components/PdfPane.jsx'
import SelectionChip from './components/SelectionChip.jsx'
import Tabs from './components/Tabs.jsx'
import UploadBar from './components/UploadBar.jsx'
import { useDoc } from './context/DocContext.jsx'

function Status({ message }) {
  return message ? <div role="status" className="bg-indigo-100 px-4 py-1 text-sm text-indigo-900">{message}…</div> : null
}

function Banner({ health, error, onRetry }) {
  const message = error
    ?? (health && !health.key_present
      ? 'No API key: AI features are off. Add GEMINI_API_KEY to backend/.env and restart the backend.'
      : null)
  if (!message) return null
  return (
    <div role="alert" className="flex items-center gap-3 bg-amber-100 px-4 py-2 text-sm text-amber-900">
      <span className="flex-1">{message}</span>
      <button className="rounded border border-amber-700 px-2" onClick={onRetry}>Check again</button>
    </div>
  )
}

export default function App() {
  const [health, setHealth] = useState(null)
  const [error, setError] = useState(null)
  const { setKeyPresent } = useDoc()

  const checkHealth = useCallback(() => {
    getHealth()
      .then((result) => { setHealth(result); setKeyPresent(!!result.key_present); setError(null) })
      .catch((err) => setError(err.message))
  }, [])
  useEffect(() => {
    checkHealth()
    // Polled so "Gemini is busy, retrying" shows while a request is still running.
    const timer = setInterval(checkHealth, 3000)
    return () => clearInterval(timer)
  }, [checkHealth])

  return (
    <div className="flex h-screen flex-col bg-slate-100 text-slate-900">
      <Banner health={health} error={error} onRetry={checkHealth} />
      <Status message={health?.status} />
      <UploadBar keyPresent={!!health?.key_present} />
      {/* Panes stack below 1000px */}
      <main className="grid min-h-0 flex-1 grid-rows-2 min-[1000px]:grid-cols-2 min-[1000px]:grid-rows-1">
        <PdfPane />
        <section className="flex min-h-0 flex-col border-l border-slate-300 bg-white">
          <SelectionChip />
          <Tabs />
        </section>
      </main>
    </div>
  )
}
