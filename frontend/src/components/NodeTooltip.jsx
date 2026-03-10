const SKIP_KEYS = new Set(['uri', 'localName', 'rdfsLabel', 'rdfsComment', 'textForEmbedding'])

export default function NodeTooltip({ node, x, y }) {
  if (!node) return null

  const props = Object.entries(node.properties || {})
    .filter(([k]) => !SKIP_KEYS.has(k))
    .slice(0, 6) // max 6 props in tooltip

  const types = (node.types || []).filter(t => t !== 'OWLNamedIndividual').join(', ')

  return (
    <div
      className="node-tooltip"
      style={{
        left: Math.min(x + 12, window.innerWidth - 300),
        top: Math.min(y + 12, window.innerHeight - 200),
      }}
    >
      <h4>{node.label || node.id?.split('#')[1]}</h4>
      {types && <div className="type-badge">{types}</div>}
      {node.properties?.rdfsComment && (
        <p className="prop" style={{ marginBottom: 6, fontSize: 11, lineHeight: 1.5 }}>
          {node.properties.rdfsComment.slice(0, 120)}
          {node.properties.rdfsComment.length > 120 ? '...' : ''}
        </p>
      )}
      {props.map(([k, v]) => (
        <div key={k} className="prop">
          {k}: <span>{String(v)}</span>
        </div>
      ))}
    </div>
  )
}
