import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL || ''

const http = axios.create({ baseURL: BASE_URL })

export const api = {
  health: () => http.get('/health').then(r => r.data),

  schema: () => http.get('/api/schema').then(r => r.data),

  query: (question, history = []) =>
    http.post('/api/query', { question, history }).then(r => r.data),

  getFullGraph: (limit = 100) =>
    http.get('/api/graph/nodes', { params: { limit } }).then(r => r.data),

  exploreNode: (uri, hops = 2) =>
    http.get('/api/graph/explore', { params: { uri, hops } }).then(r => r.data),

  ingest: (files, onProgress) => {
    const form = new FormData()
    const fileList = Array.isArray(files) ? files : [files]
    fileList.forEach(f => form.append('files', f))
    return http.post('/api/ingest', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: e => onProgress && onProgress(
        Math.round((e.loaded * 100) / (e.total || 1))
      ),
    }).then(r => r.data)
  },

  ingestStatus: (jobId) =>
    http.get(`/api/ingest/status/${jobId}`).then(r => r.data),
}
