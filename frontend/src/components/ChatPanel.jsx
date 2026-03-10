import { useState, useRef, useEffect } from 'react'
import MessageBubble from './MessageBubble'

const SAMPLE_QUERIES = [
  'What is the commission rate for physical receipt transactions?',
  'Which RBI office handles GST scheme settlements?',
  'What happens if a bank submits a wrong commission claim?',
  'What is the GST rate on agency commission?',
  'How is commission split when work is shared between banks?',
]

export default function ChatPanel({
  messages,
  loading,
  onQuery,
  highlightedSource,
  onSourceClick,
  disabled,
}) {
  const [input, setInput] = useState('')
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  function submit() {
    const q = input.trim()
    if (!q || loading || disabled) return
    setInput('')
    onQuery(q)
  }

  function handleKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <div className="chat-panel">
      <div className="chat-messages">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <h3>RBI Master Circular Assistant</h3>
            <p>Ask questions about agency commission rates, eligibility rules, settlement procedures, and more.</p>
            <div className="sample-queries">
              {SAMPLE_QUERIES.map((q, i) => (
                <button
                  key={i}
                  className="sample-query-btn"
                  onClick={() => onQuery(q)}
                  disabled={disabled}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, i) => (
            <MessageBubble
              key={i}
              message={msg}
              highlightedSource={highlightedSource}
              onSourceClick={onSourceClick}
            />
          ))
        )}

        {loading && (
          <div className="message assistant">
            <div className="bubble assistant" style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <div className="spinner" />
              Searching knowledge graph...
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      <div className="query-input-area">
        <textarea
          className="query-input"
          placeholder={disabled ? 'Ingestion in progress...' : 'Ask about RBI agency commission...'}
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKey}
          disabled={loading || disabled}
          rows={1}
        />
        <button
          className="send-btn"
          onClick={submit}
          disabled={!input.trim() || loading || disabled}
        >
          Send
        </button>
      </div>
    </div>
  )
}
