// Talks to the FastAPI backend. Change the address with VITE_API_URL in a .env file if needed.
const BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
const KEY = 'cs_token'

export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY))
export const API_BASE = BASE
export const wsUrl = (path) => `${BASE.replace(/^http/, 'ws')}${path}?token=${getToken()}`

export async function api(path, { method = 'GET', body, form } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let payload
  if (form) payload = new URLSearchParams(form)
  else if (body) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const res = await fetch(BASE + path, { method, headers, body: payload })
  if (res.status === 401 && token) {
    setToken(null)
    localStorage.removeItem('cs_user')
    window.location.assign('/login')
    throw new Error('Session expired')
  }
  if (!res.ok) {
    let msg = res.statusText
    try {
      const d = await res.json()
      if (typeof d.detail === 'string') msg = d.detail
    } catch { /* keep status text */ }
    throw new Error(msg)
  }
  return res.json()
}
