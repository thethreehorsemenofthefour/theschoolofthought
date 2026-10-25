import service from './index'

// Everything started on this machine, newest first: research briefs, projects, simulations
export const getHistory = (limit = 60) => service.get('/api/history', { params: { limit } })
export const markBriefLaunched = taskId => service.post(`/api/research/${encodeURIComponent(taskId)}/launched`)
