// One Answer: source-coloured sentences, evidence chips, and speech controls.
import { useEffect, useRef, useState } from 'react'
import { speak, splitSentences, stop } from '../speech.js'
import EvidenceChip from './EvidenceChip.jsx'

const COLOURS = {
  paper: 'border-green-500 bg-green-50', background: 'border-blue-500 bg-blue-50',
  inference: 'border-purple-500 bg-purple-50',
}
const button = 'rounded border border-slate-300 px-2 py-0.5'

export function Legend() {
  return (
    <p className="flex flex-wrap gap-2 text-xs">
      {Object.entries(COLOURS).map(([name, colour]) => <span key={name} className={`border-l-4 px-1 ${colour}`}>{name}</span>)}
    </p>
  )
}

export default function Answer({ answer, active, onSimpler, onDeeper, busy, autoSpeak = true }) {
  const [current, setCurrent] = useState(-1)
  const spoken = useRef(null)
  // Sentences numbered across segments, so the one being spoken can be highlighted.
  let count = 0
  const segments = answer.segments.map((segment) => ({
    ...segment,
    sentences: splitSentences(segment.text).map((text) => ({ text, index: count++ })),
  }))
  const lines = segments.flatMap((s) => s.sentences.map((x) => x.text))
  if (!lines.length) lines.push(...splitSentences(answer.spoken))

  const play = () => speak(lines, { onSentence: setCurrent })

  useEffect(() => {
    if (autoSpeak && active && spoken.current !== answer) {
      spoken.current = answer
      play()
    }
  }, [answer, active])
  useEffect(() => {
    if (!active) stop()
  }, [active])

  return (
    <div data-testid="answer" className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span data-testid="provider" className="rounded-full bg-slate-200 px-2 text-xs">{answer.provider}</span>
        {answer.partial && <span className="rounded-full bg-amber-100 px-2 text-xs">partial: image was shrunk</span>}
        <button className={button} onClick={stop}>⏹ Stop</button>
        <button className={button} onClick={play}>🔁 Repeat</button>
        {onSimpler && <button className={button} disabled={busy} onClick={onSimpler}>⬇ Simplify</button>}
        {onDeeper && <button className={button} disabled={busy} onClick={onDeeper}>⬆ Explain deeper</button>}
      </div>
      {segments.map((segment, i) => (
        <div key={i} className={`border-l-4 px-2 py-1 ${COLOURS[segment.source]}`} title={segment.source}>
          <p>
            {segment.sentences.map((s) => (
              <span key={s.index} className={s.index === current ? 'rounded bg-yellow-200' : ''}>{s.text} </span>
            ))}
          </p>
          <span className="flex flex-wrap gap-1">
            {segment.evidence.map((e, j) => <EvidenceChip key={j} evidence={e} />)}
          </span>
        </div>
      ))}
      {answer.missing_info && (
        <p className="rounded bg-amber-50 p-2 text-amber-900"><b>The paper doesn't say this.</b> {answer.missing_info}</p>
      )}
    </div>
  )
}
