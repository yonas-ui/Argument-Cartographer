import { LINK_STYLE, STATUS_LABEL } from '../graph.js'
import Transcript from './Transcript.jsx'

export default function DetailPanel({ analysis, selectedId, onSelect }) {
  const claim = analysis.claims.find((c) => c.id === selectedId)
  const byId = (id) => analysis.claims.find((c) => c.id === id)
  const replies = claim ? analysis.links.filter((l) => l.target === claim.id) : []
  const answers = claim ? analysis.links.filter((l) => l.source === claim.id) : []
  const quote = claim ? analysis.text.slice(claim.quote_start, claim.quote_end) : ''

  return (
    <>
      {!claim && <p className="hint">Click a claim on the map to see its source quote and everything linked to it.</p>}
      {claim && (
        <section>
          <div className="row">
            <b>{claim.speaker}</b>
            <span className={`chip ${claim.status}`}>{STATUS_LABEL[claim.status]}</span>
            <span className="chip plain">{claim.kind}</span>
          </div>
          <h3>Source quote</h3>
          <blockquote>{quote}</blockquote>
          {claim.text !== quote.trim() && <p className="hint">Map wording: {claim.text}</p>}

          {claim.status === 'unanswered' && (
            <p className="callout">Nobody else in this text responded to this point, in agreement or disagreement.</p>
          )}
          {claim.status === 'open' && (
            <p className="hint">Said in the last turn, so nobody has had a chance to respond yet.</p>
          )}

          <Relations title="Replies to this claim" items={replies} pick={(l) => l.source} byId={byId} onSelect={onSelect} />
          <Relations title="This claim replies to" items={answers} pick={(l) => l.target} byId={byId} onSelect={onSelect} />
        </section>
      )}
      <h3>Source text</h3>
      <Transcript analysis={analysis} selectedId={selectedId} />
    </>
  )
}

function Relations({ title, items, pick, byId, onSelect }) {
  if (!items.length) return null
  return (
    <>
      <h3>{title}</h3>
      <ul className="relations">
        {items.map((l) => {
          const other = byId(pick(l))
          const style = LINK_STYLE[l.type]
          return (
            <li key={`${l.source}-${l.target}`}>
              <button onClick={() => onSelect(other.id)}>
                <b style={{ color: style.color }}>{style.label}</b> · {other.speaker}: {other.text}
              </button>
            </li>
          )
        })}
      </ul>
    </>
  )
}
