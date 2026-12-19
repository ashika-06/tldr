// Shows what the user is pointing at. Quick actions arrive with the Ask/Equation routes.
import { useDoc } from '../context/DocContext.jsx'

export default function SelectionChip() {
  const { selection, setSelection } = useDoc()
  if (!selection) {
    return <p className="border-b px-3 py-2 text-sm text-slate-500">Select text in the PDF, or box a figure or equation.</p>
  }
  return (
    <div data-testid="selection-chip" className="flex items-start gap-2 border-b bg-indigo-50 px-3 py-2 text-sm">
      <span className="shrink-0 font-semibold">{selection.type} · p.{selection.page}</span>
      {selection.image_b64
        ? <img alt="Selected region" className="max-h-32 max-w-full border bg-white object-contain"
            src={`data:image/png;base64,${selection.image_b64}`} />
        : <span className="line-clamp-3 flex-1">{selection.text}</span>}
      <button aria-label="Clear selection" className="ml-auto" onClick={() => setSelection(null)}>✕</button>
    </div>
  )
}
