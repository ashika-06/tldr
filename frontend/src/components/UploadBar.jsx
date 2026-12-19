// Upload, progress, import/export of analysis.json and the privacy note.
import { useState } from 'react'
import { analyzeDoc, importAnalysis, uploadPdf } from '../api.js'
import { useDoc } from '../context/DocContext.jsx'

export default function UploadBar({ keyPresent }) {
  const { doc, openDoc, analysis, setAnalysis } = useDoc()
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  async function handleFile(event) {
    const file = event.target.files[0]
    event.target.value = '' // so the same file can be chosen again
    if (!file) return
    setError('')
    try {
      setStatus('Reading PDF…')
      const info = await uploadPdf(file)
      openDoc({ ...info, file }) // only after the backend accepted it
      // A cached analysis needs no key.
      if (keyPresent || info.cached) {
        setStatus('Analysing… this can take a few minutes')
        setAnalysis(await analyzeDoc(info.doc_id))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setStatus('')
    }
  }

  async function handleImport(event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    setError('')
    try {
      setStatus('Importing…')
      let data
      try {
        data = JSON.parse(await file.text())
      } catch {
        throw new Error('That file is not valid JSON.')
      }
      const { doc_id } = await importAnalysis(data, doc?.file ? doc.doc_id : null)
      const result = await analyzeDoc(doc_id) // returns the validated copy
      // Keep an open PDF; without one the analysis is view-only.
      openDoc(doc?.file ? { ...doc, doc_id } : { doc_id, pages: 0, title_guess: result.title })
      setAnalysis(result)
    } catch (err) {
      setError(err.message)
    } finally {
      setStatus('')
    }
  }

  function exportAnalysis() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(analysis, null, 2)], { type: 'application/json' }))
    Object.assign(document.createElement('a'), { href: url, download: 'analysis.json' }).click()
    URL.revokeObjectURL(url)
  }

  return (
    <header className="flex flex-wrap items-center gap-3 border-b border-slate-300 bg-white px-4 py-2 text-sm">
      <strong className="text-lg">TLDR</strong>
      <label className={`rounded bg-indigo-600 px-3 py-1 text-white ${status ? 'opacity-50' : 'cursor-pointer'}`}>
        Upload PDF
        <input type="file" accept="application/pdf" className="sr-only" disabled={!!status} onChange={handleFile} />
      </label>
      {doc && (
        <span data-testid="doc-info">
          <b>{doc.title_guess || doc.file?.name}</b> · {doc.file ? `${doc.pages} pages` : 'imported, no PDF'}
          {doc.scanned && ' · scanned'}
          {doc.cached && ' · cached analysis'}
        </span>
      )}
      <label className={`rounded border px-2 ${status ? 'opacity-50' : 'cursor-pointer'}`}>
        Import analysis.json
        <input type="file" accept=".json,application/json" data-testid="import" className="sr-only" disabled={!!status} onChange={handleImport} />
      </label>
      {analysis && <button className="rounded border px-2" onClick={exportAnalysis}>Export analysis.json</button>}
      {status && <span className="text-indigo-700">{status}</span>}
      {error && <span role="alert" className="text-red-700">{error}</span>}
      <span className="ml-auto text-xs text-slate-500">
        PDFs stay on your machine until analysis, which sends them to Gemini.
      </span>
    </header>
  )
}
