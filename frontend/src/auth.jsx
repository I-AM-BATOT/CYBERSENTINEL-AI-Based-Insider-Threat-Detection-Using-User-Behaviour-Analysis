import { createContext, useContext, useState } from 'react'
import { api, getToken, setToken } from '@/lib/api'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem('cs_user')) } catch { return null }
  })

  async function login(username, password) {
    const r = await api('/api/auth/login', { method: 'POST', form: { username, password } })
    setToken(r.access_token)
    localStorage.setItem('cs_user', JSON.stringify(r.user))
    setUser(r.user)
  }
  function logout() {
    setToken(null)
    localStorage.removeItem('cs_user')
    setUser(null)
  }
  return <Ctx.Provider value={{ user: getToken() ? user : null, login, logout }}>{children}</Ctx.Provider>
}
