import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Background, Controls, ReactFlow, useReactFlow } from '@xyflow/react'
import { api } from './api.js'
import { buildGraph, LINK_STYLE, NODE_H, NODE_W } from './graph.js'
import ClaimNode, { LaneNode } from './components/ClaimNode.jsx'
import DetailPanel from './components/DetailPanel.jsx'
import InputPanel from './components/InputPanel.jsx'

const nodeTypes = { claim: ClaimNode, lane: LaneNode }

/** Frames a freshly loaded map: whole map if it stays readable, otherwise top-aligned at a readable zoom. */
function Fitter({ token, nodes, containerRef, selectedId }) {
  const { setViewport, getViewport, setCenter } = useReactFlow()
  const latest = useRef(nodes)
  latest.current = nodes
  useEffect(() => {
    // Card sizes are fixed, so the bounds come straight from the layout. Wait two frames so React Flow
    // has taken in the new nodes before the viewport is set.
    let raf = requestAnimationFrame(() => { raf = requestAnimationFrame(() => {
      const box = containerRef.current?.getBoundingClientRect()
      if (!box || !latest.current.length) return
      const xs = latest.current.map((n) => n.position.x)
      const ys = latest.current.map((n) => n.position.y)
      const [minX, minY] = [Math.min(...xs), Math.min(...ys)]
      const [w, h] = [Math.max(...xs) + NODE_W - minX, Math.max(...ys) + NODE_H - minY]
      const pad = 40
      const zoom = Math.max(Math.min((box.width - 2 * pad) / w, (box.height - 2 * pad) / h, 1), 0.55)
      const x = w * zoom < box.width - 2 * pad ? (box.width - w * zoom) / 2 - minX * zoom : pad - minX * zoom
      const y = h * zoom < box.height - 2 * pad ? (box.height - h * zoom) / 2 - minY * zoom : pad - minY * zoom
      setViewport({ x, y, zoom })
    }) })
    return () => cancelAnimationFrame(raf)
  }, [token, setViewport, containerRef])
  // When a claim is picked from the side panel it may be off-screen, so pan to it.
  useEffect(() => {
    const node = latest.current.find((n) => n.id === String(selectedId))
    const box = containerRef.current?.getBoundingClientRect()
    if (!node || !box) return
    const { x, y, zoom } = getViewport()
    const left = node.position.x * zoom + x
    const top = node.position.y * zoom + y
    const visible = left >= 0 && top >= 0 && left + NODE_W * zoom <= box.width && top + NODE_H * zoom <= box.height
    if (!visible) setCenter(node.position.x + NODE_W / 2, node.position.y + NODE_H / 2, { zoom, duration: 300 })
  }, [selectedId, getViewport, setCenter, containerRef])
  return null
}

export default function App() {
  const [caps, setCaps] = useState({ llm: false })
  const [samples, setSamples] = useState([])
  const [saved, setSaved] = useState([])
  const [form, setForm] = useState({ title: '', text: '', mode: 'auto' })
  const [analysis, setAnalysis] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [onlyUnanswered, setOnlyUnanswered] = useState(false)
  const [showRestatements, setShowRestatements] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [mapToken, setMapToken] = useState(0)
  const canvasRef = useRef(null)

  const guard = async (action) => {
    try {
      setError('')
      return await action()
    } catch (err) {
      setError(err instanceof TypeError ? 'Cannot reach the backend. Is it running on port 8000?' : err.message)
    }
  }

  useEffect(() => {
    guard(async () => {
      const [c, s, list] = await Promise.all([api.capabilities(), api.samples(), api.list()])
      setCaps(c)
      setSamples(s)
      setSaved(list)
    })
  }, [])

  const show = (result) => {
    setAnalysis(result)
    setSelectedId(null)
    setMapToken((t) => t + 1)
  }

  const analyze = () => guard(async () => {
    setBusy(true)
    try {
      const result = await api.analyze(form)
      show(result)
      setSaved(await api.list())
    } finally {
      setBusy(false)
    }
  })

  const open = (id) => guard(async () => show(await api.get(id)))
  const remove = (id) => guard(async () => {
    await api.remove(id)
    if (analysis?.id === id) setAnalysis(null)
    setSaved(await api.list())
  })

  const graph = useMemo(
    () => (analysis ? buildGraph(analysis, { selectedId, onlyUnanswered, showRestatements }) : { nodes: [], edges: [] }),
    [analysis, selectedId, onlyUnanswered, showRestatements],
  )

  const download = useCallback(() => {
    const blob = new Blob([JSON.stringify(analysis, null, 2)], { type: 'application/json' })
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: 'argument-map.json' })
    a.click()
    URL.revokeObjectURL(a.href)
  }, [analysis])

  const stats = analysis?.stats
  return (
    <div className="app">
      <aside className="left">
        <h1>🧭 Argument Cartographer</h1>
        <InputPanel {...{ form, setForm, samples, caps, busy, error, saved }} activeId={analysis?.id}
          onAnalyze={analyze} onOpen={open} onDelete={remove} />
      </aside>

      <main>
        {analysis && (
          <header className="bar">
            <strong className="title">{analysis.title}</strong>
            <span className="stat unanswered">{stats.unanswered} unanswered</span>
            <span className="stat">{stats.claims} claims</span>
            <span className="stat">{stats.rebuttals} rebuttals</span>
            <span className="stat">{stats.restatements} restatements</span>
            <span className="stat" title="How this map was produced">engine: {analysis.mode}</span>
            <label className="toggle"><input type="checkbox" checked={onlyUnanswered} onChange={(e) => setOnlyUnanswered(e.target.checked)} /> Only unanswered</label>
            <label className="toggle"><input type="checkbox" checked={showRestatements} onChange={(e) => setShowRestatements(e.target.checked)} /> Restatements</label>
            <button onClick={download}>Export JSON</button>
          </header>
        )}
        {analysis?.warnings.length > 0 && <div className="warn">{analysis.warnings.join(' ')}</div>}
        {analysis ? (
          <div className="canvas" ref={canvasRef}>
            <ReactFlow nodes={graph.nodes} edges={graph.edges} nodeTypes={nodeTypes} forceColorMode="light"
              nodesDraggable={false} nodesConnectable={false} minZoom={0.15} maxZoom={1.6}
              onNodeClick={(_, node) => node.type === 'claim' && setSelectedId(Number(node.id))}
              onPaneClick={() => setSelectedId(null)}>
              <Background gap={24} color="#d9d0bc" />
              <Controls showInteractive={false} />
              <Fitter token={mapToken} nodes={graph.nodes} containerRef={canvasRef} selectedId={selectedId} />
            </ReactFlow>
            <ul className="legend" aria-label="Legend">
              {Object.entries(LINK_STYLE).map(([k, s]) => (
                <li key={k}><i style={{ borderColor: s.color, borderStyle: s.dash ? 'dashed' : 'solid' }} />{s.label}</li>
              ))}
              <li><i className="amber" />unanswered</li>
            </ul>
          </div>
        ) : (
          <div className="empty">
            <h2>Map any argument</h2>
            <p>Paste a debate, a comment thread or a meeting transcript. Every claim becomes a card, arranged in one lane per speaker.
              Arrows show who rebuts, supports or repeats whom, and points that nobody answered glow amber.</p>
            <p className="hint">Choose an example on the left to start.</p>
          </div>
        )}
      </main>

      <aside className="right">
        {analysis ? <DetailPanel analysis={analysis} selectedId={selectedId} onSelect={setSelectedId} />
          : <p className="hint">Details of the selected claim appear here.</p>}
      </aside>
    </div>
  )
}
