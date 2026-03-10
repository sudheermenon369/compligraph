import { useState, useEffect, useRef } from 'react'
import { api } from './api/client'
import StatusBar from './components/StatusBar'
import ChatPanel from './components/ChatPanel'
import GraphPanel from './components/GraphPanel'
import IngestionPanel from './components/IngestionPanel'

const HEALTH_POLL_MS = 10_000

export default function App() {
  const [messages, setMessages] = useState([])
  const [graphData, setGraphData] = useState(null)
  const [seedNodeIds, setSeedNodeIds] = useState([])
  const [loading, setLoading] = useState(false)
  const [health, setHealth] = useState(null)
  const [highlightedSource, setHighlightedSource] = useState(null)
  const [highlightedLabel, setHighlightedLabel] = useState(null)

  // Ingestion state
  const [ingestJobId, setIngestJobId] = useState(null)
  const [ingesting, setIngesting] = useState(false)

  // Load health + initial graph
  useEffect(() => {
    fetchHealth()
    loadFullGraph()
    const interval = setInterval(fetchHealth, HEALTH_POLL_MS)
    return () => clearInterval(interval)
  }, [])

  async function fetchHealth() {
    try {
      const h = await api.health()
      setHealth(h)
    } catch {
      setHealth(null)
    }
  }

  async function loadFullGraph() {
    try {
      const data = await api.getFullGraph(150)
      setGraphData(data)
      setSeedNodeIds([])
    } catch (e) {
      console.warn('Could not load graph:', e.message)
    }
  }

  async function handleQuery(question) {
    if (loading || ingesting) return
    setLoading(true)
    setHighlightedSource(null)
    setHighlightedLabel(null)

    // Add user message immediately
    const userMsg = { role: 'user', content: question }
    const updatedMessages = [...messages, userMsg]
    setMessages(updatedMessages)

    try {
      // Build history from existing messages (exclude current user turn)
      const history = messages.map(m => ({ role: m.role, content: m.content }))
      const result = await api.query(question, history)

      const assistantMsg = {
        role: 'assistant',
        content: result.answer,
        sources: result.sources,
        tokens_used: result.tokens_used,
      }
      setMessages([...updatedMessages, assistantMsg])

      // Update graph with RAG subgraph
      setGraphData(result.subgraph)
      setSeedNodeIds(result.subgraph.seed_node_ids || [])
    } catch (e) {
      setMessages([...updatedMessages, {
        role: 'assistant',
        content: `Error: ${e.response?.data?.detail || e.message}`,
        sources: [],
      }])
    } finally {
      setLoading(false)
    }
  }

  async function handleUpload(files) {
    if (ingesting) return
    setIngesting(true)
    try {
      const resp = await api.ingest(files)
      setIngestJobId(resp.job_id)
    } catch (e) {
      alert(`Upload failed: ${e.message}`)
      setIngesting(false)
    }
  }

  function handleIngestComplete(result) {
    setIngestJobId(null)
    setIngesting(false)
    // Refresh graph and health after ingestion
    loadFullGraph()
    fetchHealth()
    setMessages([])
    setSeedNodeIds([])
  }

  function handleIngestDismiss() {
    setIngestJobId(null)
    setIngesting(false)
  }

  function handleSourceClick(sourceLabel) {
    setHighlightedSource(prev => prev === sourceLabel ? null : sourceLabel)
    setHighlightedLabel(prev => prev === sourceLabel ? null : sourceLabel)
  }

  function handleNodeClick(node) {
    setHighlightedLabel(prev => prev === node.label ? null : node.label)
    setHighlightedSource(prev => prev === node.label ? null : node.label)
  }

  return (
    <>
      <StatusBar health={health} onUpload={handleUpload} />

      <div className="main-layout">
        <ChatPanel
          messages={messages}
          loading={loading}
          onQuery={handleQuery}
          highlightedSource={highlightedSource}
          onSourceClick={handleSourceClick}
          disabled={ingesting}
        />
        <GraphPanel
          graphData={graphData}
          seedNodeIds={seedNodeIds}
          highlightLabel={highlightedLabel}
          onNodeClick={handleNodeClick}
        />
      </div>

      {ingesting && ingestJobId && (
        <IngestionPanel
          jobId={ingestJobId}
          onComplete={handleIngestComplete}
          onDismiss={handleIngestDismiss}
        />
      )}
    </>
  )
}
