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

// GET /api/health -> {ok, model, key_present}
export const getHealth = () => request('/health')

// POST /api/upload -> {doc_id, pages, scanned, cached, title_guess}
export function uploadPdf(file) {
  const form = new FormData()
  form.append('file', file)
  return request('/upload', { method: 'POST', body: form })
}

// POST /api/analyze/{doc_id} -> Analysis
export const analyzeDoc = (docId) => request(`/analyze/${encodeURIComponent(docId)}`, { method: 'POST' })
