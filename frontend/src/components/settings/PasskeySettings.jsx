import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { createPasskey } from '../../utils/passkeys'
import Section from './Section'
import Field from './Field'
import Input from './Input'

export default function PasskeySettings() {
  const { t } = useTranslation()
  const [passkeys, setPasskeys] = useState([])
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function refresh() {
    const data = await api.getPasskeys()
    setPasskeys(data)
  }

  useEffect(() => { refresh().catch(err => setError(err.message)) }, [])

  async function handleAdd(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    setLoading(true)
    try {
      if (!window.isSecureContext || !navigator.credentials) throw new Error(t('settings.passkey_unsupported'))
      const setup = await api.passkeyRegisterOptions(password, name.trim())
      const credential = await createPasskey(setup.public_key)
      await api.passkeyRegisterVerify(setup.challenge_id, name.trim(), credential)
      setName('')
      setPassword('')
      await refresh()
      setMessage(t('settings.passkey_added'))
    } catch (err) {
      setError(err.message || t('settings.passkey_failed'))
    } finally {
      setLoading(false)
    }
  }

  async function handleDelete(id) {
    setError('')
    setMessage('')
    setLoading(true)
    try {
      await api.deletePasskey(id, password)
      setPassword('')
      await refresh()
      setMessage(t('settings.passkey_removed'))
    } catch (err) {
      setError(err.message || t('settings.passkey_failed'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <Section title={t('settings.passkey_title')}>
      <div className="space-y-3">
        <p className="text-sm text-slate-600">{t('settings.passkey_description')}</p>
        <p className="text-xs text-slate-500">{passkeys.length ? t('settings.passkey_mfa_on') : t('settings.passkey_empty')}</p>
        {passkeys.map(item => (
          <div key={item.credential_id} className="flex items-center gap-3 rounded-xl bg-slate-50 p-3">
            <span className="flex-1 text-sm font-medium text-slate-700">{item.name}</span>
            <button type="button" onClick={() => handleDelete(item.credential_id)} disabled={loading || !password}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 disabled:opacity-50">
              {t('settings.passkey_delete')}
            </button>
          </div>
        ))}
        <form onSubmit={handleAdd} className="space-y-3 border-t border-slate-100 pt-3">
          <Field label={t('settings.passkey_name_label')}>
            <Input value={name} onChange={event => setName(event.target.value)} maxLength={60} required />
          </Field>
          <Field label={t('settings.passkey_password_label')}>
            <Input type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="current-password" required />
          </Field>
          <button type="submit" disabled={loading || !name.trim() || !password}
            className="w-full rounded-xl bg-violet-600 py-3 text-sm font-semibold text-white disabled:opacity-60">
            {loading ? t('settings.passkey_wait') : t('settings.passkey_add')}
          </button>
        </form>
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        {message && <p role="status" className="text-sm text-emerald-700">{message}</p>}
      </div>
    </Section>
  )
}
