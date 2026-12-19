// Side card for the selected workflow step, with the actions available while paused.
import { useState } from 'react'
import { regenerateStep } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'
import { Evidence } from './OverviewPanel.jsx'
import Latex from './Latex.jsx'

const button = 'rounded border px-2 py-0.5 disabled:opacity-40'

export default function StepCard({ step, paused }) {
  const { doc, analysis, setAnalysis, setSelection, setTab, keyPresent } = useDoc()
  const [instruction, setInstruction] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  function askAbout() {
    setSelection({ type: 'text', page: step.page, text: `Workflow step ${step.id}: ${step.label}. ${step.operation}` })
    setTab('Ask')
  }

  async function regenerate() {
    setBusy(true)
    setError('')
    try {
      const update = await regenerateStep({ doc_id: doc.doc_id, step_id: step.id, instruction })
      setAnalysis((old) => ({ ...old, steps: update.steps, edges: update.edges, loops: update.loops, validation: update.validation }))
      setInstruction('')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div data-testid="step-card" className="space-y-1 rounded border p-3">
      <h3 className="font-semibold">{step.id} · {step.label} {step.figure && `(${step.figure})`}</h3>
      {['input', 'operation', 'output', 'purpose'].map((key) => (
        <p key={key}><b className="capitalize">{key}:</b> {step[key]}</p>
      ))}
      <p className="whitespace-pre-wrap">{step.what}</p>
      {step.analogy && <p><b>Analogy:</b> {step.analogy}</p>}
      {(analysis.math ?? []).filter((m) => step.equation_ids?.includes(m.id)).map((m) => (
        <div key={m.id}><Latex latex={m.latex} /><p className="text-xs text-slate-600">{m.meaning}</p></div>
      ))}
      <Evidence items={step.evidence} />
      {paused && (
        <div className="flex flex-wrap gap-2 pt-2">
          <button className={button} disabled={!keyPresent} onClick={askAbout}>🎤 Ask about this step</button>
          <button className={button} disabled={!keyPresent} onClick={() => setTab('Trace')}>🧪 Trace this step</button>
          <input aria-label="Regenerate instruction" className="min-w-0 flex-1 rounded border px-2" value={instruction}
            placeholder="optional: split into two, explain simpler…" onChange={(e) => setInstruction(e.target.value)} />
          <button className={button} disabled={!keyPresent || busy || !doc.file} onClick={regenerate}>
            {busy ? 'Regenerating…' : '↻ Regenerate step'}
          </button>
        </div>
      )}
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </div>
  )
}
