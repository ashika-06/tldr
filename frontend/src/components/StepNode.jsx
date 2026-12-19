import { Handle, Position } from '@xyflow/react'

export default function StepNode({ data }) {
  const { step, active } = data
  return (
    <div className={`w-[210px] rounded border bg-white px-2 py-1 text-center text-xs ${
      active ? 'border-indigo-600 ring-4 ring-indigo-300 shadow-lg shadow-indigo-400' : 'border-slate-400'}`}>
      <Handle type="target" position={Position.Top} />
      <b>{step.id}</b> · p.{step.page} {step.verified ? '✓' : '?'}
      <div className="line-clamp-2">{step.label}</div>
      <Handle type="source" position={Position.Bottom} />
      <Handle type="source" id="loop-out" position={Position.Right} style={{ top: '70%' }} />
      <Handle type="target" id="loop-in" position={Position.Right} style={{ top: '30%' }} />
    </div>
  )
}
