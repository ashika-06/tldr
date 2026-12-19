// Explains a box-selected figure: components, information flow, evidence.
import { useEffect, useState } from 'react'
import { ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { explainFigure } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'
import Answer, { Legend } from './Answer.jsx'
import { buildGraph } from './graph.js'

function FlowGraph({ components, flow }) {
  const graph = buildGraph(components, flow.map(([a, b]) => [a, b]), [])
  const nodes = graph.nodes.map((n) => ({ id: n.id, position: n.position, data: { label: n.data.step.name } }))
  // Edge labels are sentences and would shrink the graph to nothing; they are listed below instead.
  const edges = graph.edges
  return (
    <div className="h-80 rounded border">
      <ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.2} nodesDraggable={false} nodesConnectable={false} />
    </div>
  )
}

export default function FigurePanel({ active }) {
  const { doc, selection, keyPresent } = useDoc()
  const [result, setResult] = useState(null)
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const image = selection?.image_b64

  useEffect(() => {
    setResult(null)
    setError('')
  }, [selection])

  async function run() {
    setBusy(true)
    setError('')
    try {
      setResult(await explainFigure({ doc_id: doc.doc_id, page: selection.page, image_b64: image, question }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (!image) return <p className="text-slate-500">Use “⬚ Select figure/equation” and drag a box around a figure.</p>
  return (
    <div className="space-y-3">
      {!keyPresent && <p className="text-amber-800">View-only mode: figure explanations need an API key.</p>}
      <div className="flex gap-2">
        <input aria-label="Figure question" className="min-w-0 flex-1 rounded border px-2" value={question}
          placeholder="optional question about this figure" onChange={(e) => setQuestion(e.target.value)} />
        <button className="rounded bg-indigo-600 px-3 py-1 text-white disabled:opacity-40" disabled={!keyPresent || busy} onClick={run}>
          Explain figure
        </button>
      </div>
      {busy && <p className="text-indigo-700">Reading the figure… this can take a few minutes.</p>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {result && (
        <div data-testid="figure-result" className="space-y-3">
          {!result.readable && <p role="alert" className="font-semibold text-amber-800">I can't reliably read this figure. This is what is visible:</p>}
          <Legend />
          <Answer answer={result} active={active} autoSpeak={false} />
          {result.components.length > 0 && (
            <>
              <FlowGraph components={result.components} flow={result.flow} />
              <ol className="list-decimal pl-5">
                {result.flow.map(([a, b, label], i) => {
                  const name = (id) => result.components.find((c) => c.id === id)?.name
                  return <li key={i}>{name(a)} → {name(b)}{label && `: ${label}`}</li>
                })}
              </ol>
              <ul className="list-disc pl-5">{result.components.map((c) => <li key={c.id}><b>{c.name}</b>: {c.role}</li>)}</ul>
            </>
          )}
        </div>
      )}
    </div>
  )
}
