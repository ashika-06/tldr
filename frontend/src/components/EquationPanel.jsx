// Symbol-by-symbol decoder with a numerical example and a what-if box.
import { useEffect, useState } from 'react'
import { decodeEquation } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'
import Latex from './Latex.jsx'
import MathList from './MathList.jsx'
import { Evidence } from './OverviewPanel.jsx'

const SOURCE = { paper: 'bg-green-100', background: 'bg-blue-100', inference: 'bg-purple-100' }

export default function EquationPanel() {
  const { doc, analysis, selection, keyPresent } = useDoc()
  const [result, setResult] = useState(null)
  const [whatIf, setWhatIf] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setResult(null)
    setError('')
  }, [selection])

  async function send(question) {
    setBusy(true)
    setError('')
    try {
      const reply = await decodeEquation({ doc_id: doc.doc_id, selection, what_if: question })
      setResult((old) => (question ? { ...old, what_if: reply.what_if } : reply))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (!doc) return <p className="text-slate-500">Upload a paper first.</p>
  const example = result?.numerical_example
  return (
    <div className="space-y-3">
      {!keyPresent && <p className="text-amber-800">View-only mode: decoding needs an API key.</p>}
      {selection
        ? <button className="rounded bg-indigo-600 px-3 py-1 text-white disabled:opacity-40" disabled={!keyPresent || busy}
            onClick={() => send(null)}>Decode this {selection.type} (p.{selection.page})</button>
        : <p className="text-slate-500">Select or box an equation in the PDF, or pick one below.</p>}
      {busy && <p className="text-indigo-700">Working… this can take a few minutes.</p>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {result && (
        <div data-testid="equation-result" className="space-y-2">
          <span className="rounded-full bg-slate-200 px-2 text-xs">{result.provider}</span>
          <Latex latex={result.latex} />
          <p>{result.plain_meaning}</p>
          <table className="w-full border-collapse text-xs">
            <thead><tr><th className="border px-1">Symbol</th><th className="border px-1">Meaning</th><th className="border px-1">Units / range</th></tr></thead>
            <tbody>
              {result.symbols.map((s, i) => (
                <tr key={i}><td className="border px-1"><Latex latex={s.sym} /></td><td className="border px-1">{s.meaning}</td><td className="border px-1">{s.units_or_range}</td></tr>
              ))}
            </tbody>
          </table>
          <ol className="list-decimal pl-5">{result.step_by_step.map((s, i) => <li key={i}>{s}</li>)}</ol>
          <div className="rounded border p-2">
            <b>Numerical example</b>{' '}
            <span className={`rounded-full px-2 text-xs ${example.computed ? 'bg-green-100' : 'bg-amber-100'}`}>
              {example.computed ? '✓ computed' : 'could not compute'}
            </span>
            {example.computed && (
              <>
                <p>Inputs: {example.inputs}</p>
                <p className="whitespace-pre-wrap">{example.computation}</p>
                <p>Result: {example.result}</p>
              </>
            )}
          </div>
          <p><b>Significance:</b> {result.significance}</p>
          <Evidence items={result.evidence} />
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (whatIf.trim()) send(whatIf) }}>
            <input aria-label="What if" className="min-w-0 flex-1 rounded border px-2" value={whatIf}
              placeholder="what if d_k doubles?" onChange={(e) => setWhatIf(e.target.value)} />
            <button className="rounded border px-2 disabled:opacity-40" disabled={!keyPresent || busy || !whatIf.trim()}>Ask what-if</button>
          </form>
          {result.what_if && (
            <p data-testid="what-if" className={`rounded p-2 ${SOURCE[result.what_if.source]}`}>
              <b>{result.what_if.source}:</b> {result.what_if.answer}
            </p>
          )}
        </div>
      )}
      <MathList items={analysis?.math} />
    </div>
  )
}
