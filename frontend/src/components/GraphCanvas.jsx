import { useRef, useCallback, useState, useEffect, useMemo } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import NodeTooltip from './NodeTooltip'

const NODE_COLORS = {
  MasterCircular: '#1e40af',
  RegulatoryDocument: '#1d4ed8',
  CommissionRate: '#15803d',
  TransactionType: '#b45309',
  RBIOffice: '#7c3aed',
  Institution: '#6d28d9',
  Scheme: '#0891b2',
  TaxComponent: '#b91c1c',
  PenalInterest: '#92400e',
  CommissionSplit: '#854d0e',
  Act: '#1e3a8a',
  Section: '#1e3a8a',
  OWLClass: '#374151',
}

function nodeColor(node, seedIds) {
  if (seedIds?.has(node.id)) return '#f59e0b'  // highlight seed nodes amber
  const primaryType = (node.types || [])[0]
  return NODE_COLORS[primaryType] || '#4b5563'
}

function nodeRadius(node, seedIds) {
  return seedIds?.has(node.id) ? 8 : 5
}

const LEGEND = [
  { label: 'Seed (vector match)', color: '#f59e0b' },
  { label: 'MasterCircular', color: '#1e40af' },
  { label: 'CommissionRate', color: '#15803d' },
  { label: 'TransactionType', color: '#b45309' },
  { label: 'RBIOffice', color: '#7c3aed' },
  { label: 'Scheme', color: '#0891b2' },
  { label: 'TaxComponent / Penal', color: '#b91c1c' },
  { label: 'OWL Concept', color: '#374151' },
]

export default function GraphCanvas({ graphData, seedNodeIds, onNodeClick, highlightLabel }) {
  const fgRef = useRef()
  const mousePos = useRef({ x: 0, y: 0 })
  const [tooltip, setTooltip] = useState({ node: null, x: 0, y: 0 })

  // Memoize seedSet — avoids rebuilding fgData on every render
  const seedSet = useMemo(() => new Set(seedNodeIds || []), [seedNodeIds])

  // Memoize fgData — ForceGraph2D only restarts simulation when this reference changes.
  // Without useMemo, every tooltip state update recreates this object → simulation reheat → nodes bounce.
  const fgData = useMemo(() => ({
    nodes: (graphData?.nodes || []).map(n => ({
      ...n,
      __color: nodeColor(n, seedSet),
      __radius: nodeRadius(n, seedSet),
    })),
    links: (graphData?.edges || []).map(e => ({
      source: e.source,
      target: e.target,
      label: e.type.replace(/_/g, ' '),
    })),
  }), [graphData, seedSet])

  // Centre graph when data changes
  useEffect(() => {
    if (fgRef.current && fgData.nodes.length > 0) {
      setTimeout(() => fgRef.current?.zoomToFit(400, 40), 300)
    }
  }, [graphData])

  // onNodeHover(node, prevNode) — no mouse event is passed by react-force-graph-2d,
  // so we track cursor position via onMouseMove on the wrapper div.
  const handleNodeHover = useCallback((node) => {
    if (node) {
      setTooltip({ node, x: mousePos.current.x, y: mousePos.current.y })
    } else {
      setTooltip({ node: null, x: 0, y: 0 })
    }
  }, [])

  const handleNodeClick = useCallback((node) => {
    onNodeClick && onNodeClick(node)
    fgRef.current?.centerAt(node.x, node.y, 500)
    fgRef.current?.zoom(2, 500)
  }, [onNodeClick])

  const drawNode = useCallback((node, ctx, globalScale) => {
    const r = node.__radius || 5
    const isHighlight = highlightLabel && node.label === highlightLabel
    ctx.beginPath()
    ctx.arc(node.x, node.y, isHighlight ? r + 3 : r, 0, 2 * Math.PI)
    ctx.fillStyle = node.__color
    if (isHighlight) {
      ctx.strokeStyle = '#fff'
      ctx.lineWidth = 2
      ctx.stroke()
    }
    ctx.fill()

    if (globalScale >= 1.5) {
      ctx.font = `${10 / globalScale}px Inter, sans-serif`
      ctx.fillStyle = 'rgba(226,232,240,0.9)'
      ctx.textAlign = 'center'
      ctx.fillText(node.label?.slice(0, 25) || '', node.x, node.y + r + 10 / globalScale)
    }
  }, [highlightLabel])

  return (
    <div
      style={{ position: 'relative', width: '100%', height: '100%' }}
      onMouseMove={e => { mousePos.current = { x: e.clientX, y: e.clientY } }}
    >
      <ForceGraph2D
        ref={fgRef}
        graphData={fgData}
        backgroundColor="#0f1117"
        nodeCanvasObject={drawNode}
        nodeCanvasObjectMode={() => 'replace'}
        onNodeHover={handleNodeHover}
        onNodeClick={handleNodeClick}
        linkColor={() => 'rgba(99,102,241,0.35)'}
        linkWidth={1}
        linkDirectionalArrowLength={4}
        linkDirectionalArrowRelPos={0.9}
        linkLabel={l => l.label}
        cooldownTicks={120}
        d3AlphaDecay={0.03}
      />

      <NodeTooltip node={tooltip.node} x={tooltip.x} y={tooltip.y} />

      <div className="legend">
        {LEGEND.map(({ label, color }) => (
          <div key={label} className="legend-item">
            <div className="legend-dot" style={{ background: color }} />
            <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{label}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
