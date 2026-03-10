export default function MessageBubble({ message, onSourceClick, highlightedSource }) {
  const isUser = message.role === 'user'

  return (
    <div className={`message ${isUser ? 'user' : 'assistant'}`}>
      <div className={`bubble ${isUser ? 'user' : 'assistant'}`}>
        {message.content}
      </div>

      {!isUser && message.sources?.length > 0 && (
        <div className="references">
          <span className="references-heading">References</span>
          {message.sources.map((src, i) => (
            <div key={i} className="reference-item">
              <span className="ref-number">[{i + 1}]</span>
              <div className="ref-body">
                <div className="ref-header">
                  <span
                    className={`ref-label ${highlightedSource === src.label ? 'active' : ''}`}
                    onClick={() => onSourceClick && onSourceClick(src.label)}
                    title="Click to highlight in graph"
                  >
                    {src.label}
                  </span>
                  {src.score > 0 && (
                    <span className="ref-score">{Math.round(src.score * 100)}%</span>
                  )}
                </div>
                {src.text && <p className="ref-text">{src.text}</p>}
              </div>
            </div>
          ))}
        </div>
      )}

      {!isUser && message.tokens_used && (
        <div className="tokens-info">
          {message.tokens_used.input_tokens}↑ / {message.tokens_used.output_tokens}↓ tokens
        </div>
      )}
    </div>
  )
}
