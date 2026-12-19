// How much of the analysis is backed by the paper, and what is not.
import { useDoc } from '../context/DocContext.jsx'
import EvidenceChip from './EvidenceChip.jsx'

const ratio = (part, whole) => `${part} / ${whole}${whole ? ` (${Math.round((100 * part) / whole)}%)` : ''}`

// Every place that carries evidence, with a readable name.
function claims(analysis) {
  const { datasets = [], ...fields } = analysis.overview
  return [
    ...Object.entries(fields).filter(([, v]) => v?.evidence).map(([key, v]) => [`Overview: ${key.replace('_', ' ')}`, v.evidence]),
    ...datasets.map((d) => [`Dataset: ${d.name}`, d.evidence ?? []]),
    ...analysis.steps.map((s) => [`Step ${s.id}: ${s.label}`, s.evidence]),
  ]
}

export default function ValidationPanel() {
  const { analysis } = useDoc()
  if (!analysis) return <p className="text-slate-500">Analyse a paper to see its validation numbers.</p>
  const { coverage, validation } = analysis
  const unverified = claims(analysis).flatMap(([name, items]) => items.filter((e) => !e.verified).map((e) => ({ name, e })))
  const missing = claims(analysis).filter(([, items]) => !items.length).map(([name]) => name)
  const stats = [
    ['Sections covered', ratio(coverage.covered, coverage.total_sections)],
    ['Quotes verified', ratio(validation.quotes_verified, validation.quotes_total)],
    ['Steps grounded', ratio(validation.steps_grounded, validation.steps_total)],
  ]

  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-3 gap-2">
        {stats.map(([name, value]) => (
          <div key={name} data-testid="stat" className="rounded border p-2">
            <dt className="text-xs text-slate-500">{name}</dt>
            <dd className="text-lg font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      {validation.limited && <p className="text-amber-800">Verification is limited: the scanned pages could not be transcribed.</p>}
      <p className="text-xs text-slate-500">
        Verified means the quote is on that page. It does not prove the explanation is right. Coverage is the model's own section list.
      </p>
      {coverage.missing_added?.length > 0 && <p><b>Added by the coverage pass:</b> {coverage.missing_added.join(', ')}</p>}
      <h3 className="font-semibold">Unverified items ({unverified.length + missing.length})</h3>
      {!unverified.length && !missing.length && <p>None: every quote was found.</p>}
      <ul className="space-y-1">
        {unverified.map(({ name, e }, i) => (
          <li key={i}><EvidenceChip evidence={e} /> <b>{name}</b>: “{e.quote}”</li>
        ))}
        {missing.map((name) => <li key={name}><b>{name}</b>: no quote given</li>)}
      </ul>
    </div>
  )
}
