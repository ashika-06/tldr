// Steps -> React Flow nodes and edges, laid out top to bottom with dagre.
import dagre from '@dagrejs/dagre'

const WIDTH = 210
const HEIGHT = 60

export function buildGraph(steps, edges, loops) {
  const layout = new dagre.graphlib.Graph()
  layout.setGraph({ rankdir: 'TB', nodesep: 40, ranksep: 45 })
  layout.setDefaultEdgeLabel(() => ({}))
  steps.forEach((s) => layout.setNode(s.id, { width: WIDTH, height: HEIGHT }))
  // Loop edges are left out of the layout so they cannot flip the top-to-bottom order.
  edges.forEach(([a, b]) => layout.setEdge(a, b))
  dagre.layout(layout)

  const nodes = steps.map((step) => {
    const { x, y } = layout.node(step.id)
    return { id: step.id, type: 'step', position: { x: x - WIDTH / 2, y: y - HEIGHT / 2 }, data: { step } }
  })
  // Models sometimes repeat an edge; duplicate ids would confuse React.
  const unique = [...new Map(edges.map((e) => [e.join('>'), e])).values()]
  const flow = unique.map(([a, b]) => ({ id: `${a}-${b}`, source: a, target: b, animated: true }))
  const back = loops.map(([a, b, label], i) => ({
    id: `loop-${i}`, source: a, target: b, sourceHandle: 'loop-out', targetHandle: 'loop-in', type: 'smoothstep',
    animated: true, label: label && /repeat/i.test(label) ? label : `repeat${label ? `: ${label}` : ''}`,
    style: { stroke: '#7c3aed', strokeDasharray: '6 4' },
  }))
  return { nodes, edges: [...flow, ...back] }
}
