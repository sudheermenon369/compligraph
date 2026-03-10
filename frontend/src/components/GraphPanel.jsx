import GraphCanvas from './GraphCanvas'

export default function GraphPanel({ graphData, seedNodeIds, highlightLabel, onNodeClick }) {
  const nodeCount = graphData?.nodes?.length ?? 0
  const edgeCount = graphData?.edges?.length ?? 0

  return (
    <div className="graph-panel">
      <div className="graph-header">
        <span>Knowledge Graph</span>
        {nodeCount > 0 && (
          <span style={{ marginLeft: 'auto' }}>
            {nodeCount} nodes · {edgeCount} relationships
            {seedNodeIds?.length > 0 && ` · ${seedNodeIds.length} matched by vector search`}
          </span>
        )}
      </div>

      <div className="graph-canvas-wrap">
        {nodeCount === 0 ? (
          <div style={{
            height: '100%', display: 'flex', alignItems: 'center',
            justifyContent: 'center', color: 'var(--text-muted)', flexDirection: 'column', gap: 8
          }}>
            <span style={{ fontSize: 32 }}>⬡</span>
            <span>No graph data. Run ingestion first.</span>
          </div>
        ) : (
          <GraphCanvas
            graphData={graphData}
            seedNodeIds={seedNodeIds}
            onNodeClick={onNodeClick}
            highlightLabel={highlightLabel}
          />
        )}
      </div>
    </div>
  )
}
