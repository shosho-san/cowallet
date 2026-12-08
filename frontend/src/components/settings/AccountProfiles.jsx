import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import Section from './Section'
import AccountLinks from './AccountLinks'

function AccountRow({ account, members, onSaved, t }) {
  const [nickname, setNickname] = useState(account.nickname)
  const [profile, setProfile] = useState(account.profile)
  const [saved, setSaved] = useState(account)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const source = members.find(member => member.id === account.source_user_id)
  const changed = nickname.trim() !== saved.nickname || profile !== saved.profile
  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError(false)
    try {
      const result = await api.saveAccountProfile(account.key, { nickname, profile })
      setNickname(result.nickname)
      setSaved(result)
      await onSaved?.(result)
    } catch { setError(true) }
    finally { setBusy(false) }
  }
  return <form onSubmit={save} className="space-y-2 border-b py-3 last:border-0">
    <p className="text-sm font-semibold">{[account.provider, account.name].filter(Boolean).join(' · ')}</p>
    <p className="text-xs text-slate-500">{[source?.name, account.live_id && '#' + account.live_id].filter(Boolean).join(' · ')}</p>
    <fieldset disabled={busy} className="flex flex-wrap items-end gap-2 text-sm">
      <label className="min-w-32 flex-1">{t('settings.account_nickname')}
        <input value={nickname} maxLength={80} placeholder={account.provider || account.name}
          onChange={event => setNickname(event.target.value)} className="block w-full rounded-lg border p-2" /></label>
      <label>{t('settings.account_profile')}
        <select value={profile} onChange={event => setProfile(event.target.value)} className="block rounded-lg border p-2">
          <option value="auto">{t('settings.bank_auto_owner')}</option>
          <option value="joint">{t('month_detail.joint_account_tag')}</option>
          {members.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}
        </select></label>
      {changed && <button className="rounded-lg bg-violet-600 px-3 py-2 text-white">{t('settings.save_profile')}</button>}
    </fieldset>
    {error && <p role="alert">{t('settings.bank_owner_error')}</p>}
  </form>
}

export default function AccountProfiles({ onSaved }) {
  const { t } = useTranslation()
  const [data, setData] = useState(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    let active = true
    api.getAccountProfiles().then(value => { if (active) setData(value) })
      .catch(() => { if (active) setError(true) })
    return () => { active = false }
  }, [])
  async function profileSaved(key, result) {
    setData(previous => ({ ...previous, accounts: previous.accounts.map(row =>
      row.key === key ? { ...row, ...result } : row) }))
    await onSaved?.()
  }
  return <>
    {data && <AccountLinks {...data} links={data.links || []}
      onChange={links => setData(previous => ({ ...previous, links }))} />}
    <Section title={t('settings.account_profiles')}>
      {error && <p role="alert">{t('settings.bank_owner_error')}</p>}
      {data?.accounts.length === 0 && <p className="text-sm">{t('settings.no_accounts_yet')}</p>}
      {data?.accounts.map(account => <AccountRow key={account.key} account={account} members={data.members}
        t={t} onSaved={result => profileSaved(account.key, result)} />)}
    </Section>
  </>
}
