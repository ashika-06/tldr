import { useEffect, useState } from 'react'
import { useDoc } from '../context/DocContext.jsx'
import EquationPanel from './EquationPanel.jsx'
import FigurePanel from './FigurePanel.jsx'
import OverviewPanel from './OverviewPanel.jsx'
import RevisePanel from './RevisePanel.jsx'
import TracePanel from './TracePanel.jsx'
import ValidationPanel from './ValidationPanel.jsx'
import VoiceAssistant from './VoiceAssistant.jsx'
import WorkflowPanel from './WorkflowPanel.jsx'

const TABS = {
  Overview: OverviewPanel, Ask: VoiceAssistant, Workflow: WorkflowPanel, Equation: EquationPanel,
  Figure: FigurePanel, Trace: TracePanel, Revise: RevisePanel, Validation: ValidationPanel,
}

export default function Tabs() {
  const { doc, tab, setTab } = useDoc()
  // A visited panel stays mounted (hidden), so answers and player state survive tab switches.
  const [visited, setVisited] = useState([tab])
  useEffect(() => setVisited((seen) => (seen.includes(tab) ? seen : [...seen, tab])), [tab])

  return (
    <>
      <nav role="tablist" className="flex flex-wrap border-b px-2">
        {Object.keys(TABS).map((name) => (
          <button key={name} role="tab" aria-selected={name === tab} onClick={() => setTab(name)}
            className={`px-3 py-2 text-sm ${name === tab ? 'border-b-2 border-indigo-600 font-semibold' : 'text-slate-500'}`}>
            {name}
          </button>
        ))}
      </nav>
      {visited.map((name) => {
        const Panel = TABS[name]
        return (
          // Keyed by paper: a new upload starts every panel fresh.
          <div key={`${doc?.doc_id}-${name}`} role="tabpanel" hidden={name !== tab}
            className="min-h-0 flex-1 overflow-auto p-4 text-sm">
            <Panel active={name === tab} />
          </div>
        )
      })}
    </>
  )
}
