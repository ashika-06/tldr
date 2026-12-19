// "p.4 ✓" (verified) or "p.4 ?" (unverified). Click: jump to the page and highlight the quote.
import { useDoc } from '../context/DocContext.jsx'

export default function EvidenceChip({ evidence }) {
  const { showEvidence } = useDoc()
  return (
    <button title={evidence.quote} onClick={() => showEvidence(evidence)}
      className={`rounded-full px-2 text-xs ${evidence.verified ? 'bg-green-100 text-green-800' : 'bg-amber-100 text-amber-800'}`}>
      p.{evidence.page} {evidence.verified ? '✓' : '?'}
    </button>
  )
}
