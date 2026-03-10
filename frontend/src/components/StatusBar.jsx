import { useRef } from 'react'

export default function StatusBar({ health, onUpload }) {
  const fileRef = useRef()

  const dot = health
    ? (health.neo4j_connected && health.vector_index_ready ? 'ok' : 'warn')
    : 'err'

  const statusText = health
    ? health.vector_index_ready
      ? `Neo4j connected · ${health.node_count} nodes indexed`
      : 'Neo4j connected · vector index not ready (run ingestion)'
    : 'Connecting...'

  function handleFile(e) {
    const files = Array.from(e.target.files || [])
    if (files.length > 0) onUpload(files)
    e.target.value = ''
  }

  return (
    <div className="status-bar">
      <span className="title">RBI Master Circular · Graph RAG</span>
      <span className={`status-dot ${dot}`} />
      <span className="status-text">{statusText}</span>
      <button className="upload-btn" onClick={() => fileRef.current.click()}>
        Upload new TTL
      </button>
      <input
        ref={fileRef}
        type="file"
        accept=".ttl"
        multiple
        style={{ display: 'none' }}
        onChange={handleFile}
      />
    </div>
  )
}
