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
export const verifyEvent = (simulationId, runId, eventId) =>
  service.post(`${base(simulationId)}/verify`, { run_id: runId, event_id: eventId })
export const verifyRecord = (simulationId, runId, record) =>
  service.post(`${base(simulationId)}/verify`, { run_id: runId, record })

// Quiet poll for headers and strips: null until the simulation has an audit trail,
// without the shared client's console errors on every 404.
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5001'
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
export const peekChain = simulationId => simulationId ? peek(`${base(simulationId)}/chain`) : Promise.resolve(null)
// Every block with its Merkle leaves, for drawing the whole chain at once.
export const peekChainFull = simulationId => simulationId ? peek(`${base(simulationId)}/chain/full`) : Promise.resolve(null)
// Every decision with its outcome, annotation and anchoring block (latest run).
export const peekDecisions = simulationId => simulationId ? peek(`${base(simulationId)}/decisions`) : Promise.resolve(null)
