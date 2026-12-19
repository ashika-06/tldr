// PDF viewer: one page at a time (fast on long papers), text selection,
// box-select crop and the evidence highlight overlay.
import { useEffect, useRef, useState } from 'react'
import { Document, Page, pdfjs } from 'react-pdf'
import 'react-pdf/dist/Page/AnnotationLayer.css'
import 'react-pdf/dist/Page/TextLayer.css'
import { useDoc } from '../context/DocContext.jsx'
import { cropCanvas, toBox } from './crop.js'

// Must be set in the module that renders <Document>.
pdfjs.GlobalWorkerOptions.workerSrc = new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url).toString()
const OPTIONS = { cMapUrl: '/pdfjs/cmaps/', wasmUrl: '/pdfjs/wasm/', standardFontDataUrl: '/pdfjs/standard_fonts/' }
const MIN_BOX = 20 // px; anything smaller is an accidental click

export default function PdfPane() {
  const { doc, page, goToPage, highlight, setSelection } = useDoc()
  const [zoom, setZoom] = useState(1)
  const [regionMode, setRegionMode] = useState(false)
  const [drag, setDrag] = useState(null) // {start, end} in CSS px relative to the page
  const [pageWidth, setPageWidth] = useState(null) // unscaled width in PDF points
  const [paneWidth, setPaneWidth] = useState(600)
  const scroller = useRef(null)
  const sheet = useRef(null)

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setPaneWidth(entry.contentRect.width))
    observer.observe(scroller.current)
    return () => observer.disconnect()
  }, [])

  const width = Math.max(paneWidth * zoom, 200)
  const scale = pageWidth ? width / pageWidth : 0 // PDF points -> screen px
  const marks = highlight?.page === page ? highlight.rects : []

  function point(event) {
    const bounds = sheet.current.getBoundingClientRect()
    return {
      x: Math.min(Math.max(event.clientX - bounds.left, 0), bounds.width),
      y: Math.min(Math.max(event.clientY - bounds.top, 0), bounds.height),
    }
  }

  function startDrag(event) {
    event.currentTarget.setPointerCapture(event.pointerId)
    const start = point(event)
    setDrag({ start, end: start })
  }

  function finishDrag(event) {
    if (!drag) return
    const box = toBox(drag.start, point(event))
    setDrag(null)
    const canvas = sheet.current.querySelector('canvas')
    if (box.width < MIN_BOX || box.height < MIN_BOX || !canvas) return
    setSelection({ type: 'figure', image_b64: cropCanvas(canvas, box), page })
    setRegionMode(false)
  }

  function captureText() {
    const selected = window.getSelection()
    const text = selected?.toString().trim()
    if (!regionMode && text && sheet.current.contains(selected.anchorNode)) {
      setSelection({ type: 'text', text, page })
    }
  }

  const button = 'rounded border border-slate-300 bg-white px-2 py-0.5 disabled:opacity-40'
  return (
    <section className="flex min-h-0 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-300 bg-slate-50 px-3 py-1 text-sm">
        <button className={button} disabled={!doc || page <= 1} onClick={() => goToPage(page - 1)}>Prev</button>
        <span>
          Page{' '}
          <input aria-label="Page number" type="number" className="w-14 rounded border bg-white px-1"
            value={page} disabled={!doc} onChange={(e) => goToPage(Number(e.target.value))} />{' '}
          / {doc?.pages || '–'}
        </span>
        <button className={button} disabled={!doc?.file || page >= doc.pages} onClick={() => goToPage(page + 1)}>Next</button>
        <button className={button} aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(z - 0.25, 0.5))}>−</button>
        <span>{Math.round(zoom * 100)}%</span>
        <button className={button} aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(z + 0.25, 3))}>+</button>
        <button className={`${button} ${regionMode ? '!bg-indigo-600 text-white' : ''}`} disabled={!doc?.file}
          aria-pressed={regionMode} onClick={() => setRegionMode((on) => !on)}>
          ⬚ Select figure/equation
        </button>
      </div>
      <div ref={scroller} className="min-h-0 flex-1 overflow-auto [scrollbar-gutter:stable]">
        {!doc?.file && <p className="p-6 text-slate-500">Upload a PDF to start reading.</p>}
        {doc?.file && (
          <Document key={doc.doc_id} file={doc.file} options={OPTIONS} loading={<p className="p-6">Opening PDF…</p>}
            error={<p className="p-6 text-red-700">This PDF could not be displayed.</p>}
            onItemClick={({ pageNumber }) => goToPage(pageNumber)}>
            <div ref={sheet} className="relative mx-auto w-fit shadow" onMouseUp={captureText}>
              {/* At least 2x pixels so cropped figures stay readable */}
              <Page pageNumber={page} width={width} devicePixelRatio={Math.max(window.devicePixelRatio, 2)}
                onLoadSuccess={(loaded) => setPageWidth(loaded.originalWidth)} />
              {marks.map(([x0, y0, x1, y1], i) => (
                <div key={`${highlight.page}-${i}-${x0}-${y0}`} data-testid="highlight"
                  ref={i === 0 ? (node) => node?.scrollIntoView({ block: 'nearest' }) : undefined}
                  className="pointer-events-none absolute z-10 bg-yellow-300/40 outline outline-yellow-500"
                  style={{ left: x0 * scale, top: y0 * scale, width: (x1 - x0) * scale, height: (y1 - y0) * scale }} />
              ))}
              {regionMode && (
                <div data-testid="region-layer" className="absolute inset-0 z-20 cursor-crosshair touch-none"
                  onPointerDown={startDrag} onPointerUp={finishDrag}
                  onPointerMove={(e) => drag && setDrag({ ...drag, end: point(e) })}>
                  {drag && <div className="absolute border-2 border-indigo-600 bg-indigo-300/20"
                    style={toBox(drag.start, drag.end)} />}
                </div>
              )}
            </div>
          </Document>
        )}
      </div>
    </section>
  )
}
