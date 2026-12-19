// Point and ask: the selection is sent automatically, the question is spoken or typed.
import { useEffect, useRef, useState } from 'react'
import { askQuestion } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'
import { canListen, listen, stop } from '../speech.js'
import Answer, { Legend } from './Answer.jsx'
import ExplainPanel, { LEVELS } from './ExplainPanel.jsx'

export default function VoiceAssistant({ active }) {
  const { doc, selection, page, level, setLevel, setCurrentStep, keyPresent } = useDoc()
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState([]) // {q, level, selection, answer}
  const [listening, setListening] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const stopMic = useRef(() => {})

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && stop()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  async function ask(text, atLevel = level, at = selection ?? { type: 'none', page }) {
    if (!text.trim() || busy) return
    stop()
    stopMic.current()
    setBusy(true)
    setError('')
    try {
      const history = turns.slice(-6).map((t) => ({ q: t.q, a: t.answer.spoken }))
      const answer = await askQuestion({ doc_id: doc.doc_id, question: text, selection: at, level: atLevel, history })
      setTurns((all) => [...all, { q: text, level: atLevel, selection: at, answer }])
      setCurrentStep(answer.related_step) // highlights the node in the Workflow tab
      setQuestion('')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function toggleMic() {
    if (listening) return stopMic.current()
    setError('')
    setListening(true)
    stopMic.current = listen({ onText: setQuestion, onError: setError, onEnd: () => setListening(false) })
  }

  // Re-ask the last question one level lower or higher.
  function reask(turn, direction) {
    const next = LEVELS[LEVELS.indexOf(turn.level) + direction]
    if (!next) return undefined
    return () => { setLevel(next); ask(turn.q, next, turn.selection) }
  }

  if (!doc) return <p className="text-slate-500">Upload a paper first.</p>
  const last = turns.at(-1)
  return (
    <div className="space-y-3">
      {!keyPresent && <p className="text-amber-800">View-only mode: asking needs an API key in backend/.env.</p>}
      <p className="text-slate-500">
        Asking about {selection ? `your ${selection.type} selection on page ${selection.page}` : `page ${page}`} · level: {level}
      </p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
        <button type="button" onClick={toggleMic} disabled={!keyPresent || busy} aria-pressed={listening}
          className={`rounded border px-3 ${listening ? 'bg-red-600 text-white' : ''} disabled:opacity-40`}>
          {listening ? '● Listening' : '🎤 Mic'}
        </button>
        <input aria-label="Question" className="min-w-0 flex-1 rounded border px-2 py-1" value={question}
          placeholder="Ask: what does this mean?" onChange={(e) => setQuestion(e.target.value)} />
        <button className="rounded bg-indigo-600 px-3 text-white disabled:opacity-40" disabled={!keyPresent || busy || !question.trim()}>
          Send
        </button>
      </form>
      {!canListen && <p className="text-amber-800">Speech input is not supported in this browser. Type instead.</p>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {busy && <p className="text-indigo-700">Thinking… this can take up to a minute when the fast model is busy.</p>}
      {last && (
        <>
          <Legend />
          <p className="font-semibold">{last.q}</p>
          <Answer answer={last.answer} active={active} busy={busy} onSimpler={reask(last, -1)} onDeeper={reask(last, 1)} />
        </>
      )}
      <ExplainPanel active={active} />
    </div>
  )
}
