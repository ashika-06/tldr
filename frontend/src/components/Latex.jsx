// The only place that injects HTML: KaTeX output. Broken LaTeX shows as raw text.
import katex from 'katex'
import 'katex/dist/katex.min.css'

export default function Latex({ latex }) {
  const source = String(latex || '').replace(/^\$+|\$+$/g, '')
  if (!source) return null
  // throwOnError false: a parse error is rendered in red instead of crashing.
  const html = katex.renderToString(source, { throwOnError: false, displayMode: true, trust: false })
  return <div className="overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />
}
