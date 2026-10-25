import service from './index'

// Landing page: questions about the prompt, the research job, and the model profile.
export const grillPrompt = prompt => service.post('/api/research/grill', { prompt })
export const startResearch = (prompt, answers) => service.post('/api/research/start', { prompt, answers })
export const getResearch = taskId => service.get(`/api/research/${encodeURIComponent(taskId)}`)

export const getModelSettings = () => service.get('/api/settings/models')
export const setModelProfile = profile => service.post('/api/settings/models', { profile })
