const BASE = import.meta.env.VITE_API_URL ?? ''

async function request(path, options) {
  const res = await fetch(`${BASE}/api${path}`, { headers: { 'Content-Type': 'application/json' }, ...options })
  if (!res.ok) {
    let detail = ''
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : ''
    } catch { /* not JSON */ }
    throw new Error(detail || `Request failed (${res.status})`)
  }
  return res.status === 204 ? null : res.json()
}

export const api = {
  capabilities: () => request('/capabilities'),
  samples: () => request('/samples'),
  list: () => request('/analyses'),
  get: (id) => request(`/analyses/${id}`),
  analyze: (body) => request('/analyses', { method: 'POST', body: JSON.stringify(body) }),
  remove: (id) => request(`/analyses/${id}`, { method: 'DELETE' }),
}
