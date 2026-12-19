// The nine overview fields with their evidence chips.
import { useDoc } from '../context/DocContext.jsx'
import EvidenceChip from './EvidenceChip.jsx'
import MathList from './MathList.jsx'

const FIELDS = [
  ['problem', 'Problem'], ['research_gap', 'Research gap'], ['novelty', 'Novelty'], ['methodology', 'Methodology'],
  ['datasets', 'Datasets'], ['results', 'Results'], ['limitations', 'Limitations'],
  ['prerequisites', 'Prerequisites'], ['future_scope', 'Future scope'],
]

export function Evidence({ items }) {
  if (!items?.length) return <span className="text-xs text-amber-700">no evidence quote</span>
  return (
    <span className="flex flex-wrap gap-1">
      {items.map((item, i) => <EvidenceChip key={i} evidence={item} />)}
    </span>
  )
}

function Field({ name, value }) {
  if (name === 'datasets') {
    return value?.length ? value.map((d, i) => (
      <div key={i} className="mb-2"><b>{d.name}</b>: {d.details} <Evidence items={d.evidence} /></div>
    )) : <p>None reported.</p>
  }
  if (name === 'prerequisites') {
    return value?.length ? (
      <ul className="list-disc pl-5">
        {value.map((p, i) => <li key={i}><b>{p.concept}</b>: {p.quick_explanation} <i>({p.why_needed})</i></li>)}
      </ul>
    ) : <p>None listed.</p>
  }
  return <><p className="whitespace-pre-wrap">{value?.text || 'The paper doesn’t say this.'}</p><Evidence items={value?.evidence} /></>
}

export default function OverviewPanel() {
  const { analysis } = useDoc()
  if (!analysis) return <p className="text-slate-500">Upload a paper (or import analysis.json) to see its overview.</p>
  if (analysis.paper_type === 'not_a_paper') {
    return <p role="alert" className="text-amber-800">This does not look like a research paper, so it was not analysed.</p>
  }
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold">{analysis.title}</h2>
        <p className="text-slate-600">{analysis.one_line}</p>
        {analysis.language !== 'en' && <p className="text-amber-700">Original language: {analysis.language}. Explained in English.</p>}
      </div>
      {FIELDS.map(([key, label]) => (
        <section key={key} data-testid={`field-${key}`}>
          <h3 className="font-semibold text-indigo-700">{label}</h3>
          <Field name={key} value={analysis.overview?.[key]} />
        </section>
      ))}
      <MathList items={analysis.math} />
    </div>
  )
}
