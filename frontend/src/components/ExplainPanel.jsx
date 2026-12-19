// Beginner / Intermediate / Advanced explanations of the current selection.
import { useEffect, useState } from 'react'
import { explainSelection } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'
import Answer from './Answer.jsx'

export const LEVELS = ['beginner', 'intermediate', 'advanced']

export default function ExplainPanel({ active }) {
  const { doc, selection, page, setLevel, keyPresent } = useDoc()
  const [answers, setAnswers] = useState({}) // per level, for the current selection
  const [shown, setShown] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setAnswers({})
    setShown(null)
    setError('')
  }, [selection])

  async function show(level) {
    setLevel(level)
    setShown(level)
    setError('')
    if (answers[level]) return
    setBusy(true)
    try {
      const at = selection ?? { type: 'none', page }
      const answer = await explainSelection({ doc_id: doc.doc_id, selection: at, level })
      setAnswers((all) => ({ ...all, [level]: answer }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2 border-t pt-3">
      <h3 className="font-semibold">Explain this {selection ? 'selection' : 'page'}</h3>
      <div className="flex gap-2">
        {LEVELS.map((level) => (
          <button key={level} disabled={!keyPresent || busy} onClick={() => show(level)}
            className={`rounded border px-2 capitalize disabled:opacity-40 ${shown === level ? 'bg-indigo-600 text-white' : ''}`}>
            {level}
          </button>
        ))}
      </div>
      {busy && <p className="text-indigo-700">Explaining…</p>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {answers[shown] && <Answer answer={answers[shown]} active={active} autoSpeak={false} />}
    </div>
  )
}
