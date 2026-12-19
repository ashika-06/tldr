// Run the paper's method on the user's own input.
import { useEffect, useState } from 'react'
import { traceInput } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'
import TraceCard, { Value } from './TraceCard.jsx'

const MAX_INPUT = 2000

export default function TracePanel({ active }) {
  const { doc, analysis, trace, setTrace, currentStep, keyPresent, setTab, setPlayRequest } = useDoc()
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => setInput(String(analysis?.trace_hint?.example_input ?? '')), [analysis?.trace_hint?.example_input])
  useEffect(() => {
    if (active) document.querySelector('[data-testid=trace-card].ring-2')?.scrollIntoView({ block: 'nearest' })
  }, [active, trace])

  if (!analysis?.steps?.length) return <p className="text-slate-500">Analyse a paper first.</p>
  const label = (id) => analysis.steps.find((s) => s.id === id)?.label

  async function run() {
    setBusy(true)
    setError('')
    setTrace(null)
    try {
      setTrace(await traceInput({ doc_id: doc.doc_id, user_input: input }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-3">
      {!keyPresent && <p className="text-amber-800">View-only mode: tracing needs an API key.</p>}
      <p className="text-slate-500">{analysis.trace_hint?.input_type}</p>
      <textarea aria-label="Trace input" className="h-28 w-full rounded border p-2" maxLength={MAX_INPUT}
        value={input} onChange={(e) => setInput(e.target.value)} />
      <div className="flex gap-3">
        <button className="rounded bg-indigo-600 px-3 py-1 text-white disabled:opacity-40"
          disabled={!keyPresent || busy || !input.trim()} onClick={run}>Run</button>
        {trace?.valid && <button className="rounded border px-3" onClick={() => { setPlayRequest((n) => n + 1); setTab('Workflow') }}>▶ Play trace</button>}
        <span className="text-xs text-slate-500">{input.length} / {MAX_INPUT}</span>
      </div>
      {busy && <p className="text-indigo-700">Running the method… this can take a few minutes.</p>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {trace && !trace.valid && (
        <div role="alert" className="rounded bg-amber-50 p-2">
          <p>{trace.reason}</p>
          {trace.suggested_input && <button className="underline" onClick={() => setInput(trace.suggested_input)}>Use suggested input</button>}
        </div>
      )}
      {trace?.steps.some((s) => !s.computed) && (
        <p role="note" className="rounded bg-amber-50 p-2 text-amber-900">
          Estimated: no code was run, so the numbers may be wrong. Check them, or run again for a computed trace.
        </p>
      )}
      {trace?.steps.map((s) => <TraceCard key={s.id} step={s} label={label(s.id)} highlight={s.id === currentStep} />)}
      {trace?.valid && (
        <div data-testid="trace-final" className="rounded border-2 border-indigo-600 p-2">
          <b>Result</b> <span className="rounded-full bg-slate-200 px-2 text-xs">{trace.provider}</span>
          <Value kind="matrix" value={trace.final.output} />
          <p>{trace.final.meaning}</p>
        </div>
      )}
    </div>
  )
}
