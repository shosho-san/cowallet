import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import Section from './Section'

export default function BankOwners() {
  const { t } = useTranslation()
  const [data, setData] = useState(null)
  const [provider, setProvider] = useState('')
  const [user, setUser] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  useEffect(() => {
    let active = true
    api.getBankOwners().then(result => { if (active) setData(result) })
      .catch(() => { if (active) setError(true) })
    return () => { active = false }
  }, [])

  async function save(name, value) {
    setBusy(true)
    setError(false)
    try {
      await api.assignBankOwner(name.trim(), value ? Number(value) : null)
      setData(await api.getBankOwners())
      setProvider('')
      setUser('')
    } catch { setError(true) }
    finally { setBusy(false) }
  }
  const options = data?.members.map(member => <option key={member.id} value={member.id}>{member.name}</option>)
  return <Section title={t('settings.bank_owners')}>
    <fieldset disabled={busy || !data} className="space-y-3">
      {data?.banks.map(bank => <label key={bank.provider} className="flex items-center justify-between gap-2 text-sm">
        {bank.provider}
        <select value={bank.user_id ?? ''} onChange={e => save(bank.provider, e.target.value)}
          className="rounded-lg border p-2"><option value="">{t('settings.bank_auto_owner')}</option>{options}</select>
      </label>)}
      <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); save(provider, user) }}>
        <input aria-label={t('settings.bank_name')} placeholder={t('settings.bank_name')} maxLength={200}
          className="min-w-0 flex-1 rounded-lg border p-2 text-sm" value={provider} onChange={e => setProvider(e.target.value)} />
        <select aria-label={t('settings.bank_owner')} required value={user} onChange={e => setUser(e.target.value)}
          className="rounded-lg border p-2 text-sm"><option value="">{t('settings.bank_owner')}</option>{options}</select>
        <button disabled={!provider.trim() || !user} className="rounded-lg bg-violet-600 px-3 py-2 text-sm text-white disabled:opacity-50">
          {t('settings.add_owner_bank')}</button>
      </form>
    </fieldset>
    {error && <p role="alert" className="text-sm text-red-600">{t('settings.bank_owner_error')}</p>}
  </Section>
}
