import { useState } from 'react'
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
  const [active, setActive] = useState('Overview')
  const Panel = TABS[active]
  return (
    <>
      <nav role="tablist" className="flex flex-wrap border-b px-2">
        {Object.keys(TABS).map((name) => (
          <button key={name} role="tab" aria-selected={name === active} onClick={() => setActive(name)}
            className={`px-3 py-2 text-sm ${name === active ? 'border-b-2 border-indigo-600 font-semibold' : 'text-slate-500'}`}>
            {name}
          </button>
        ))}
      </nav>
      <div role="tabpanel" className="min-h-0 flex-1 overflow-auto p-4 text-sm"><Panel /></div>
    </>
  )
}
