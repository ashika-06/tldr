// Animated workflow: graph, player with narration and captions, and the step card.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Background, Controls, ReactFlow, ReactFlowProvider, useNodesInitialized, useReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useDoc } from '../context/DocContext.jsx'
import { speak, splitSentences, stop } from '../speech.js'
import { buildGraph } from './graph.js'
import StepCard from './StepCard.jsx'
import StepNode from './StepNode.jsx'
import TraceCard from './TraceCard.jsx'

const NODE_TYPES = { step: StepNode }
const button = 'rounded border px-2 py-0.5 disabled:opacity-40'

function Player({ active }) {
  const { analysis, currentStep, setCurrentStep, trace, playRequest } = useDoc()
  const [playing, setPlaying] = useState(false)
  const [rate, setRate] = useState(1)
  const [captions, setCaptions] = useState(true)
  const [caption, setCaption] = useState('')
  const flow = useReactFlow()
  const ready = useNodesInitialized()
  const seenRequest = useRef(0)
  const steps = analysis.steps
  const index = steps.findIndex((s) => s.id === currentStep)
  const step = steps[index]
  const graph = useMemo(() => buildGraph(steps, analysis.edges, analysis.loops), [analysis])
  const nodes = graph.nodes.map((n) => ({ ...n, data: { ...n.data, active: n.id === currentStep } }))
  const traced = trace?.steps.find((s) => s.id === currentStep)

  function go(next) {
    const target = steps[Math.min(Math.max(next, 0), steps.length - 1)]
    if (target) setCurrentStep(target.id)
  }

  function toggle() {
    if (!playing && !step) go(0)
    setPlaying((on) => !on)
  }

  // Narrate the current step; move on when it has been spoken.
  useEffect(() => {
    if (!playing || !step) return undefined
    const lines = splitSentences(step.narration)
    speak(lines, {
      rate,
      onSentence: (i) => setCaption(lines[i] ?? ''),
      onDone: (completed) => {
        if (!completed) return
        if (index + 1 < steps.length) setCurrentStep(steps[index + 1].id)
        else setPlaying(false)
      },
    })
    return stop
  }, [playing, currentStep, rate])

  useEffect(() => { if (!active) setPlaying(false) }, [active])

  useEffect(() => {
    if (playRequest === seenRequest.current) return
    seenRequest.current = playRequest
    setCurrentStep(trace?.steps[0]?.id ?? steps[0]?.id)
    setPlaying(true)
  }, [playRequest])

  // Pan to the active node.
  useEffect(() => {
    if (active && ready && step) flow.fitView({ nodes: [{ id: step.id }], duration: 500, maxZoom: 1.1 })
  }, [currentStep, active, ready])

  useEffect(() => {
    if (!active) return undefined
    const onKey = (e) => {
      if (/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName)) return
      if (e.code === 'Space') { e.preventDefault(); toggle() }
      if (e.key === 'ArrowRight') go(index + 1)
      if (e.key === 'ArrowLeft') go(index - 1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button className={button} onClick={() => go(index - 1)} disabled={index <= 0}>⏮ Prev</button>
        <button className={button} onClick={toggle}>{playing ? '⏸ Pause' : '▶ Play'}</button>
        <button className={button} onClick={() => go(index + 1)} disabled={index >= steps.length - 1}>⏭ Next</button>
        <select aria-label="Speed" className="rounded border" value={rate} onChange={(e) => setRate(Number(e.target.value))}>
          {[0.75, 1, 1.25, 1.5].map((r) => <option key={r} value={r}>{r}×</option>)}
        </select>
        <label><input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} /> captions</label>
        <span className="text-slate-500">{step ? `${index + 1} / ${steps.length}` : `${steps.length} steps`}</span>
      </div>
      {captions && playing && <p data-testid="caption" className="rounded bg-slate-900 p-2 text-white">{caption}</p>}
      <div className="h-96 rounded border">
        <ReactFlow nodes={nodes} edges={graph.edges} nodeTypes={NODE_TYPES} fitView minZoom={0.2}
          nodesDraggable={false} nodesConnectable={false}
          onNodeClick={(_, node) => { setPlaying(false); setCurrentStep(node.id) }}>
          <Background />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      {traced && <TraceCard step={traced} label="(your input)" />}
      {step ? <StepCard key={step.id} step={step} paused={!playing} />
        : <p className="text-slate-500">Press Play, or click a step.</p>}
    </div>
  )
}

export default function WorkflowPanel({ active }) {
  const { analysis } = useDoc()
  if (!analysis?.steps?.length) return <p className="text-slate-500">Analyse a paper to see its workflow.</p>
  return <ReactFlowProvider><Player active={active} /></ReactFlowProvider>
}
