// Equations of the paper, each openable in the Equation tab.
import { useDoc } from '../context/DocContext.jsx'
import Latex from './Latex.jsx'

export default function MathList({ items }) {
  const { setSelection, setTab } = useDoc()
  if (!items?.length) return null
  return (
    <section data-testid="math-list" className="space-y-1">
      <h3 className="font-semibold text-indigo-700">Equations</h3>
      {items.map((m) => (
        <div key={m.id} className="rounded border p-2">
          <Latex latex={m.latex} />
          <p className="text-xs text-slate-600">{m.meaning}</p>
          <button className="rounded border px-2 text-xs" onClick={() => {
            setSelection({ type: 'equation', text: m.latex, page: m.page || 1 })
            setTab('Equation')
          }}>Decode · p.{m.page}</button>
        </div>
      ))}
    </section>
  )
}
