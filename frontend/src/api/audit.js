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
