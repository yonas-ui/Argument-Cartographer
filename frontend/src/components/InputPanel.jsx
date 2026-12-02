const MODES = [
  ['auto', 'Auto', 'Uses Claude when an API key is set, otherwise the offline engine'],
  ['offline', 'Offline', 'Rule-based. Nothing leaves your machine. Rougher results'],
  ['llm', 'Claude', 'Best results. Sends the text to the Anthropic API'],
]

export default function InputPanel({ form, setForm, samples, caps, busy, error, saved, activeId, onAnalyze, onOpen, onDelete }) {
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))
  return (
    <>
      <h2>New map</h2>
      <label>Title (optional)
        <input maxLength={120} value={form.title} onChange={(e) => set({ title: e.target.value })} />
      </label>
      <label>Debate, thread or transcript
        <textarea rows={10} value={form.text} placeholder={'Maya: Remote work is more productive.\nDan: I disagree...\n\nor paste a comment thread, one comment per paragraph.'}
          onChange={(e) => set({ text: e.target.value })} />
      </label>
      <label>Try an example
        <select value="" onChange={(e) => { const s = samples[e.target.value]; if (s) set({ title: s.name, text: s.text }) }}>
          <option value="">Choose…</option>
          {samples.map((s, i) => <option key={s.name} value={i}>{s.name}</option>)}
        </select>
      </label>

      <fieldset>
        <legend>Analysis engine</legend>
        {MODES.map(([value, label, hint]) => (
          <label key={value} className="radio" title={hint}>
            <input type="radio" name="mode" value={value} checked={form.mode === value}
              disabled={value === 'llm' && !caps.llm} onChange={() => set({ mode: value })} />
            {label}
          </label>
        ))}
        {!caps.llm && <p className="hint">Claude mode is off. Start the backend with ANTHROPIC_API_KEY set to enable it.</p>}
        {caps.llm && form.mode !== 'offline' && <p className="hint">The text will be sent to the Anthropic API.</p>}
      </fieldset>

      <button className="primary" disabled={busy || form.text.trim().length < 20} onClick={onAnalyze}>
        {busy ? 'Mapping…' : 'Map the argument'}
      </button>
      {error && <p className="error" role="alert">{error}</p>}

      <h2>Saved maps</h2>
      <ul className="saved">
        {saved.map((s) => (
          <li key={s.id} className={s.id === activeId ? 'active' : ''}>
            <button onClick={() => onOpen(s.id)}>
              <span>{s.title}</span>
              <small>{s.claims} claims · {s.unanswered} unanswered</small>
            </button>
            <button className="x" aria-label={`Delete ${s.title}`} onClick={() => confirm(`Delete "${s.title}"?`) && onDelete(s.id)}>✕</button>
          </li>
        ))}
        {!saved.length && <li className="hint">Nothing saved yet.</li>}
      </ul>
    </>
  )
}
