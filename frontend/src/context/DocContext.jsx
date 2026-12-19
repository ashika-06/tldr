// Shared state: the open document, its analysis and what the user is pointing at.
import { createContext, useContext, useState } from 'react'

const DocContext = createContext(null)
export const useDoc = () => useContext(DocContext)

export function DocProvider({ children }) {
  const [doc, setDoc] = useState(null) // upload response plus the File shown by react-pdf
  const [analysis, setAnalysis] = useState(null)
  const [selection, setSelection] = useState(null) // {type, text?, image_b64?, page}
  const [page, setPage] = useState(1)
  const [highlight, setHighlight] = useState(null) // {page, rects}
  const [currentStep, setCurrentStep] = useState(null)
  const [level, setLevel] = useState('intermediate')
  const [tab, setTab] = useState('Overview')
  const [keyPresent, setKeyPresent] = useState(false) // false = view-only: LLM buttons disabled
  const [trace, setTrace] = useState(null) // last TraceResult, also shown by the workflow player
  const [playRequest, setPlayRequest] = useState(0) // "Play trace" bumps this; the player starts

  // Everything tied to the previous paper must go when a new one is opened.
  function openDoc(next) {
    setDoc(next)
    setAnalysis(null)
    setSelection(null)
    setHighlight(null)
    setCurrentStep(null)
    setTrace(null)
    setPlayRequest(0)
    setPage(1)
  }

  function goToPage(number) {
    setPage(Math.min(Math.max(number, 1), doc?.pages || 1))
    setHighlight(null)
  }

  // Called by EvidenceChip: jump to the page and draw the quote's rectangles.
  function showEvidence(evidence) {
    setPage(evidence.page)
    setHighlight({ page: evidence.page, rects: evidence.rects ?? [] })
  }

  const value = {
    doc, openDoc, analysis, setAnalysis, selection, setSelection, page, goToPage,
    highlight, showEvidence, currentStep, setCurrentStep, level, setLevel,
    tab, setTab, keyPresent, setKeyPresent, trace, setTrace, playRequest, setPlayRequest,
  }
  return <DocContext.Provider value={value}>{children}</DocContext.Provider>
}
