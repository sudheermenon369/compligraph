import { useState, useEffect } from 'react'
import { api } from '../api/client'

export default function IngestionPanel({ jobId, onComplete, onDismiss }) {
  const [jobStatus, setJobStatus] = useState(null)

  useEffect(() => {
    if (!jobId) return
    let cancelled = false

    async function poll() {
      while (!cancelled) {
        try {
          const s = await api.ingestStatus(jobId)
          if (!cancelled) {
            setJobStatus(s)
            if (s.status === 'done' || s.status === 'error') break
          }
        } catch (e) {
          if (!cancelled) {
            setJobStatus({ status: 'error', progress: 0, message: String(e), result: null })
          }
          break
        }
        await new Promise(r => setTimeout(r, 2000))
      }
    }
    poll()
    return () => { cancelled = true }
  }, [jobId])

  const isError = jobStatus?.status === 'error'
  const isDone = jobStatus?.status === 'done'
  const progress = jobStatus?.progress ?? 5
  const message = jobStatus?.message ?? 'Queued...'

  return (
    <div className="ingestion-overlay">
      <div className="ingestion-card">
        <h3>
          {isDone ? 'Ingestion Complete' : isError ? 'Ingestion Failed' : 'Rebuilding Knowledge Graph'}
        </h3>

        <div className="progress-bar-wrap">
          <div className="progress-bar" style={{ width: `${progress}%` }} />
        </div>

        <p className={`ingestion-msg ${isError ? 'error' : isDone ? 'success' : ''}`}>
          {message}
        </p>

        {isDone && jobStatus?.result && (
          <div style={{ fontSize: 12, color: 'var(--text-muted)', lineHeight: 2 }}>
            {jobStatus.result.files_ingested > 1 && (
              <div>Files ingested: <strong style={{ color: 'var(--text)' }}>{jobStatus.result.files_ingested}</strong></div>
            )}
            <div>Nodes loaded: <strong style={{ color: 'var(--text)' }}>{jobStatus.result.nodes_loaded}</strong></div>
            <div>Relationships: <strong style={{ color: 'var(--text)' }}>{jobStatus.result.relationships_loaded}</strong></div>
            <div>Embeddings: <strong style={{ color: 'var(--text)' }}>{jobStatus.result.embedding_count}</strong></div>
          </div>
        )}

        {(isDone || isError) ? (
          <button
            className="send-btn"
            onClick={() => isDone ? onComplete(jobStatus.result) : onDismiss()}
          >
            {isDone ? 'Continue' : 'Dismiss'}
          </button>
        ) : (
          <div className="spinner" style={{ alignSelf: 'center' }} />
        )}
      </div>
    </div>
  )
}
