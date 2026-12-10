import { createContext, useContext, useState, useEffect } from 'react'
import { api, clearCache, clearSession } from '../api'

import { clearTestSession, getTestPartner, readUser, saveUser, startTestSession, testingAccount } from '../session'

const AuthContext = createContext(null)

// À la déconnexion, l'appareil cesse de recevoir les notifications de ce compte (téléphone prêté ou
// partagé). En arrière-plan, avec le jeton de la session qui se termine : la déconnexion n'attend pas.
async function forgetPushOnDevice(token) {
  try {
    const reg = 'serviceWorker' in navigator ? await navigator.serviceWorker.getRegistration() : null
    const sub = reg && await reg.pushManager?.getSubscription()
    if (!sub) return
    const { endpoint, keys } = sub.toJSON()
    if (token) {
      await fetch('/api/push/subscribe', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ endpoint, keys }),
      }).catch(() => {})
    }
    await sub.unsubscribe()
  } catch { /* navigateur sans notifications : rien à faire */ }
}

export function AuthProvider({ children }) {
  const [user, setUser]     = useState(readUser)
  const [config, setConfig] = useState(null)
  const [ready, setReady]   = useState(false)
  // Mode sombre retiré (2026-10-19) : seule la couleur du fond changeait, pas les écrans ;
  // un iPhone réglé en sombre pouvait afficher du texte clair sur des cartes blanches.
  const [darkMode, setDarkMode] = useState(false)
  useEffect(() => {
    // Une page restaurée par le navigateur doit relire l'identité de son onglet.
    const onPageShow = event => { if (event.persisted) window.location.reload() }
    const onStorage = event => {
      if (event.storageArea !== localStorage || (event.key !== 'user' && event.key !== null)) return
      const previous = JSON.parse(event.oldValue || 'null')
      const next = JSON.parse(event.newValue || 'null')
      if (!next || previous?.userId !== next.userId) {
        clearTestSession()
        window.location.reload()
      }
    }
    window.addEventListener('pageshow', onPageShow)
    window.addEventListener('storage', onStorage)
    return () => {
      window.removeEventListener('pageshow', onPageShow)
      window.removeEventListener('storage', onStorage)
    }
  }, [])
  useEffect(() => {
    document.documentElement.classList.remove('dark')
    localStorage.removeItem('darkMode')
  }, [])

  useEffect(() => {
    if (!user) { setReady(true); return }
    api.getConfig()
      .then(setConfig)
      .catch(() => {})
      .finally(() => setReady(true))
  }, [user?.userId])

  function login(tokenData) {
    const userData = {
      token:       tokenData.access_token,
      userId:      tokenData.user_id,
      username:    tokenData.username,
      displayName: tokenData.display_name ?? tokenData.username,
    }
    saveUser(userData)
    setUser(userData)
  }

  const testPartner = getTestPartner(user, config)
  function testOtherAccount() {
    if (!testPartner) return
    startTestSession({
      actorId: user.userId,
      userId: testPartner.id,
      username: testPartner.login,
      displayName: testPartner.name,
    })
  }

  function logout() {
    const token = localStorage.getItem('token')
    clearCache()
    clearSession()
    setUser(null)
    setConfig(null)
    forgetPushOnDevice(token)
    if (testingAccount) window.location.replace('/login')
  }

  async function refreshConfig() {
    const cfg = await api.getConfig()
    setConfig(cfg)
    return cfg
  }

  // Après un changement de mot de passe, les anciens jetons ne valent plus rien : on garde le nouveau
  function updateToken(token) {
    // Test requests continue to authenticate with the original member’s token.
    if (testingAccount) return
    const updated = { ...user, token }
    saveUser(updated)
    setUser(updated)
  }

  function updateDisplayName(newDisplayName) {
    const updated = { ...user, displayName: newDisplayName }
    saveUser(updated)
    setUser(updated)
  }

  // Détermine si l'utilisateur connecté est user1 ou user2
  function getMyUserKey() {
    if (!user || !config) return null
    const user1Login = config.user1_login ?? config.user1_username
    return user.username === user1Login ? 'user1' : 'user2'
  }

  function toggleDarkMode() {
    setDarkMode(d => !d)
  }

  return (
    <AuthContext.Provider value={{ user, config, ready, login, logout, testPartner, testOtherAccount, getMyUserKey, refreshConfig, updateDisplayName, updateToken, darkMode, toggleDarkMode }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
