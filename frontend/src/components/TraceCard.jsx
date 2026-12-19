// One traced step: input -> operation -> output -> what changed.
export function Value({ kind, value }) {
  if (Array.isArray(value) && value.length && value.every(Array.isArray) && (kind === 'table' || kind === 'matrix')) {
    return (
      <table className="border-collapse text-xs">
        <tbody>
          {value.map((row, i) => (
            <tr key={i}>{row.map((cell, j) => <td key={j} className="border px-2">{String(cell)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    )
  }
  const text = typeof value === 'string' ? value : JSON.stringify(value)
  return <code className="block overflow-x-auto whitespace-pre-wrap text-xs">{text}</code>
}

const BADGES = { computed: 'bg-green-100 text-green-800', estimated: 'bg-amber-100 text-amber-800', simulated: 'bg-purple-100 text-purple-800' }

export default function TraceCard({ step, label, highlight }) {
  if (!step.computed) {
    return (
      <div data-testid="trace-card" className="rounded border border-amber-400 bg-amber-50 p-2">
        <b>{step.id} {label}</b>: {step.failed ? 'failed, ' : ''}{step.reason}
      </div>
    )
  }
  const badges = ['computed', ...(step.simulated ? ['simulated'] : [])]
  return (
    <div data-testid="trace-card" className={`space-y-1 rounded border p-2 ${highlight ? 'border-indigo-600 ring-2 ring-indigo-300' : ''}`}>
      <div className="flex flex-wrap gap-2">
        <b>{step.id} {label}</b>
        {badges.map((b) => <span key={b} className={`rounded-full px-2 text-xs ${BADGES[b]}`}>{b === 'computed' ? '✓ computed' : b}</span>)}
      </div>
      <p className="text-xs font-semibold">Input</p><Value kind={step.output_kind} value={step.step_input} />
      <p className="text-xs font-semibold">Operation</p><p>{step.operation}</p>
      <p className="text-xs font-semibold">Output</p><Value kind={step.output_kind} value={step.output} />
      <p className="text-xs font-semibold">What changed</p><p>{step.explain_change}</p>
    </div>
  )
}
