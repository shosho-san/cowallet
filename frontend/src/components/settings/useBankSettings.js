import { useState, useEffect, useRef } from 'react'
import { api } from '../../api'

// Connexion bancaire : état (résumé aussi dans le sommaire), choix de la banque, comptes suivis
export function useBankSettings({ setError, confirmArm }) {
  const [bankStatus,      setBankStatus]      = useState(null)
  const [bankConnecting,  setBankConnecting]  = useState(false)
  const [bankDisconnecting, setBankDisc]      = useState(false)
  const [showBankPicker,  setShowBankPicker]  = useState(false)
  const [aspsps,          setAspsps]          = useState([])
  const [aspspsLoading,   setAspspsLoading]   = useState(false)
  const [aspspCountry,    setAspspCountry]    = useState('FR')
  const [aspspSearch,     setAspspSearch]     = useState('')

  const revision = useRef(0)

  useEffect(() => {
    const initial = revision.current
    // D'abord sans l'échéance (immédiat), puis avec : Enable Banking met parfois 15 s à répondre
    let full = false
    api.getBankStatus(false).then(s => { if (!full && revision.current === initial) setBankStatus(s) }).catch(() => {})
    api.getBankStatus().then(s => { full = true; if (revision.current === initial) setBankStatus(s) }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!showBankPicker) return
    let active = true
    api.getAspsps(aspspCountry).then(data => {
      if (active) setAspsps(data)
    }).catch(err => {
      if (!active) return
      setError(err.message)
      setShowBankPicker(false)
    }).finally(() => {
      if (active) setAspspsLoading(false)
    })
    return () => { active = false }
  }, [showBankPicker, aspspCountry, setError])

  function openBankPicker() {
    setAspspSearch('')
    setAspspsLoading(true)
    setShowBankPicker(true)
  }

  function changeAspspCountry(country) {
    if (country === aspspCountry) return
    setAspspSearch('')
    setAspspsLoading(true)
    setAspspCountry(country)
  }

  async function handleBankConnect(aspspName, country = aspspCountry, replacesId = null) {
    setShowBankPicker(false)
    setBankConnecting(true)
    try {
      const returnTo = `${window.location.origin}/bank/callback`
      const { connect_url } = await api.startBankConnect(returnTo, aspspName, country, replacesId)
      window.location.href = connect_url
    } catch (err) {
      setError(err.message)
      setBankConnecting(false)
    }
  }

  async function handleBankDisconnect(id) {
    if (!confirmArm(`bank-${id}`)) return
    setBankDisc(true)
    try {
      await api.deleteBankConnection(id)
      revision.current++
      setBankStatus(s => {
        const connections = s.connections.filter(bank => bank.id !== id)
        return { ...s, ...connections[0], connected: connections.length > 0, connections }
      })
    } catch (err) {
      setError(err.message)
    } finally {
      setBankDisc(false)
    }
  }

  async function handleToggleAccount(id) {
    try {
      const res = await api.toggleBankAccount(id)
      revision.current++
      setBankStatus(s => ({
        ...s,
        connections: s.connections.map(bank => ({
          ...bank,
          accounts: bank.accounts.map(a => a.id === id ? { ...a, enabled: res.enabled } : a),
        })),
      }))
    } catch (err) {
      setError(err.message)
    }
  }

  return {
    async refreshBankStatus() {
      const current = ++revision.current
      const status = await api.getBankStatus(false)
      if (current === revision.current) setBankStatus(status)
    },
    bankStatus, bankConnecting, bankDisconnecting, showBankPicker, setShowBankPicker,
    aspsps, aspspsLoading, aspspCountry, changeAspspCountry, aspspSearch, setAspspSearch,
    openBankPicker, handleBankConnect, handleBankDisconnect, handleToggleAccount,
  }
}
