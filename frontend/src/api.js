// Every fetch lives here. Only routes the backend really has are listed;
// add a wrapper when a new route is added to backend/main.py.

export class ApiError extends Error {
  constructor(code, message) {
    super(message)
    this.code = code
  }
}

async function request(path, options) {
  let response
  let body
  try {
    response = await fetch(`/api${path}`, options)
    body = await response.json()
  } catch {
    // No connection, or the Vite proxy returned a non-JSON error because uvicorn is down.
    throw new ApiError('NETWORK', 'Cannot reach the backend. Is uvicorn running on port 8000?')
  }
  if (!response.ok) throw new ApiError(body.code, body.error)
  return body
}

const postJson = (path, body) =>
  request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

// GET /api/health -> {ok, model, key_present}
export const getHealth = () => request('/health')

// POST /api/upload -> {doc_id, pages, scanned, cached, title_guess}
export function uploadPdf(file) {
  const form = new FormData()
  form.append('file', file)
  return request('/upload', { method: 'POST', body: form })
}

// POST /api/import analysis.json -> {doc_id}; docId of an open PDF re-checks the quotes against it
export const importAnalysis = (data, docId) =>
  postJson(`/import${docId ? `?doc_id=${encodeURIComponent(docId)}` : ''}`, data)

// POST /api/analyze/{doc_id} -> Analysis
export const analyzeDoc = (docId) => request(`/analyze/${encodeURIComponent(docId)}`, { method: 'POST' })

// POST /api/ask -> Answer + provider
export const askQuestion = (body) => postJson('/ask', body)

// POST /api/explain -> Answer + provider
export const explainSelection = (body) => postJson('/explain', body)

// POST /api/trace -> TraceResult + provider
export const traceInput = (body) => postJson('/trace', body)

// POST /api/regenerate-step -> {steps, edges, loops, validation}
export const regenerateStep = (body) => postJson('/regenerate-step', body)

// POST /api/equation -> EquationResult + provider
export const decodeEquation = (body) => postJson('/equation', body)

// POST /api/figure -> Answer + components, flow, readable
export const explainFigure = (body) => postJson('/figure', body)
