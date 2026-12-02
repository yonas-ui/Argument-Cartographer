import { MarkerType } from '@xyflow/react'

export const NODE_W = 250
export const NODE_H = 112
const LANE_GAP = 70
const ROW_GAP = 30
const TURN_GAP = 28

export const SPEAKER_COLORS = ['#1f5f9e', '#b5443a', '#2f7d5b', '#9a6a00', '#6b3fa0', '#0f766e', '#a3427a', '#546e7a']
export const LINK_STYLE = {
  rebuts: { color: '#c2362b', dash: undefined, label: 'rebuts' },
  supports: { color: '#2f7d5b', dash: undefined, label: 'supports' },
  restates: { color: '#7a7468', dash: '6 5', label: 'restates' },
}
export const STATUS_LABEL = {
  unanswered: 'Unanswered', answered: 'Answered', contested: 'Contested', open: 'Last word', evidence: 'Evidence',
}

export function speakersOf(analysis) {
  const list = []
  for (const t of analysis.turns) if (!list.includes(t.speaker)) list.push(t.speaker)
  return list
}

/** One lane per speaker, time running downwards, so the debate reads top to bottom. */
export function buildGraph(analysis, { selectedId, onlyUnanswered, showRestatements }) {
  const speakers = speakersOf(analysis)
  const colorOf = (s) => SPEAKER_COLORS[speakers.indexOf(s) % SPEAKER_COLORS.length]
  const laneX = (s) => speakers.indexOf(s) * (NODE_W + LANE_GAP)

  const connected = new Set()
  if (selectedId != null) {
    connected.add(selectedId)
    for (const l of analysis.links) {
      if (l.source === selectedId) connected.add(l.target)
      if (l.target === selectedId) connected.add(l.source)
    }
  }

  const nodes = speakers.map((s) => ({
    id: `lane-${s}`, type: 'lane', position: { x: laneX(s), y: -76 }, draggable: false, selectable: false,
    data: { label: s, color: colorOf(s) },
  }))

  let cursor = 0
  for (const turn of analysis.turns) {
    let y = cursor
    for (const claim of analysis.claims.filter((c) => c.turn === turn.index)) {
      const highlight = claim.status === 'unanswered'
      nodes.push({
        id: String(claim.id), type: 'claim', position: { x: laneX(claim.speaker), y }, draggable: false,
        selected: claim.id === selectedId,
        data: {
          claim, color: colorOf(claim.speaker),
          dim: (onlyUnanswered && !highlight) || (selectedId != null && !connected.has(claim.id)),
        },
      })
      y += NODE_H + ROW_GAP
    }
    cursor = y + TURN_GAP
  }

  const edges = analysis.links
    .filter((l) => showRestatements || l.type !== 'restates')
    .map((l) => {
      const style = LINK_STYLE[l.type]
      const active = selectedId != null && (l.source === selectedId || l.target === selectedId)
      const faded = (selectedId != null && !active) || onlyUnanswered
      return {
        id: `${l.source}-${l.target}`, source: String(l.source), target: String(l.target),
        label: style.label, labelBgPadding: [4, 2], labelStyle: { fontSize: 11, fill: style.color, fontWeight: 600 },
        labelBgStyle: { fill: '#f6f1e6' },
        markerEnd: { type: MarkerType.ArrowClosed, color: style.color },
        style: { stroke: style.color, strokeWidth: active ? 3 : 2, strokeDasharray: style.dash, opacity: faded ? 0.18 : 1 },
      }
    })
  return { nodes, edges }
}
