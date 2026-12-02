import { useEffect, useMemo, useRef } from 'react'

/** The full source text, with the selected claim and the claims linked to it highlighted. */
export default function Transcript({ analysis, selectedId }) {
  const mark = useRef(null)

  const pieces = useMemo(() => {
    const ranges = []
    if (selectedId != null) {
      const related = new Set()
      for (const l of analysis.links) {
        if (l.source === selectedId) related.add(l.target)
        if (l.target === selectedId) related.add(l.source)
      }
      for (const c of analysis.claims) {
        if (c.id === selectedId) ranges.push({ start: c.quote_start, end: c.quote_end, cls: 'sel' })
        else if (related.has(c.id)) ranges.push({ start: c.quote_start, end: c.quote_end, cls: 'rel' })
      }
    }
    const cuts = [...new Set([0, analysis.text.length, ...ranges.flatMap((r) => [r.start, r.end])])].sort((a, b) => a - b)
    const out = []
    for (let i = 0; i < cuts.length - 1; i++) {
      const [a, b] = [cuts[i], cuts[i + 1]]
      const classes = ranges.filter((r) => r.start <= a && r.end >= b).map((r) => r.cls)
      out.push({ a, b, cls: classes.includes('sel') ? 'sel' : classes[0] ?? '' })
    }
    return out
  }, [analysis, selectedId])

  useEffect(() => { mark.current?.scrollIntoView({ block: 'center' }) }, [selectedId, analysis])

  return (
    <pre className="transcript">
      {pieces.map((p) => p.cls
        ? <mark key={p.a} ref={p.cls === 'sel' ? mark : undefined} className={p.cls}>{analysis.text.slice(p.a, p.b)}</mark>
        : analysis.text.slice(p.a, p.b))}
    </pre>
  )
}
