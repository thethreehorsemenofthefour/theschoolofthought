import service from './index'

// Read-only audit chain API (backend/mirofish_audit/flask_api.py), plus verification.
const base = simulationId => `/api/audit/${encodeURIComponent(simulationId)}`
const params = runId => ({ params: runId ? { run_id: runId } : {} })

export const listAuditSimulations = () => service.get('/api/audit/simulations')
export const listAuditRuns = simulationId => service.get(`${base(simulationId)}/runs`)
export const getChain = (simulationId, runId) => service.get(`${base(simulationId)}/chain`, params(runId))
export const getBlock = (simulationId, batchId, runId) =>
  service.get(`${base(simulationId)}/blocks/${encodeURIComponent(batchId)}`, params(runId))
export const getAuditEvent = (simulationId, eventId, runId) =>
  service.get(`${base(simulationId)}/events/${encodeURIComponent(eventId)}`, params(runId))
export const getThoughtGraph = (simulationId, runId) => service.get(`${base(simulationId)}/graph`, params(runId))
// An anchoring transaction read from the validator by the backend (the public Explorer
// cannot reach a local validator), with the block of this simulation it anchors.
export const getTransaction = (simulationId, signature) =>
  service.get(`${base(simulationId)}/tx/${encodeURIComponent(signature)}`)
export const verifyEvent = (simulationId, runId, eventId) =>
  service.post(`${base(simulationId)}/verify`, { run_id: runId, event_id: eventId })
export const verifyRecord = (simulationId, runId, record) =>
  service.post(`${base(simulationId)}/verify`, { run_id: runId, record })

// Quiet poll for headers and strips: null until the simulation has an audit trail,
// without the shared client's console errors on every 404.
const API_BASE = import.meta.env.VITE_API_BASE_URL || ''  // same origin: Vite proxies /api to the backend
async function peek (path) {
  try {
    const response = await fetch(`${API_BASE}${path}`)
    if (!response.ok) return null
    const body = await response.json()
    return body.success ? body.data : null
  } catch (e) {
    return null
  }
}
const query = runId => (runId ? `?run_id=${encodeURIComponent(runId)}` : '')
const none = Promise.resolve(null)
// runId is an audit run id; omitted means the newest audit run.
export const peekChain = (simulationId, runId) => simulationId ? peek(`${base(simulationId)}/chain${query(runId)}`) : none
// Every block with its Merkle leaves, for drawing the whole chain at once.
export const peekChainFull = (simulationId, runId) => simulationId ? peek(`${base(simulationId)}/chain/full${query(runId)}`) : none
// Every decision with its outcome, annotation and anchoring block.
export const peekDecisions = (simulationId, runId) => simulationId ? peek(`${base(simulationId)}/decisions${query(runId)}`) : none

// CoT reading vs. activations for this simulation (experiments/cot_vs_interp); null until it has run
export const peekReasoningCheck = simulationId => simulationId ? peek(`${base(simulationId)}/reasoning-check`) : none

// MiroFish run history: the current run, archived runs (feed kept) and older audit-only runs.
const sim = simulationId => `/api/simulation/${encodeURIComponent(simulationId)}`
export const peekRuns = simulationId => simulationId ? peek(`${sim(simulationId)}/runs`) : none
export const peekRunActions = (simulationId, archiveId) =>
  simulationId && archiveId ? peek(`${sim(simulationId)}/runs/${encodeURIComponent(archiveId)}/actions`) : none
