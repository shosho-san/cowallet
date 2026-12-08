import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import Section from './Section'

export default function AccountLinks({ accounts, members, links, onChange }) {
  const { t } = useTranslation()
  const [first, setFirst] = useState('')
  const [second, setSecond] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const label = key => {
    const account = accounts.find(row => row.key === key)
    if (!account) return ''
    const member = members.find(person => person.id === account.source_user_id)
    return [account.nickname || account.provider, account.name, member?.name,
      account.live_id && '#' + account.live_id].filter(Boolean).join(' · ')
  }
  const linkable = accounts.filter(account => account.linkable)
  const source = linkable.find(row => row.key === first)
  const targets = linkable.filter(row => row.key !== first && !(row.wallet && source?.wallet)
    && !links.some(link => [link.first, link.second].includes(first)
                        && [link.first, link.second].includes(row.key)))
  async function change(a, b, remove) {
    setBusy(true)
    setError(false)
    try {
      if (remove) {
        await api.unlinkAccounts(a, b)
        onChange(links.filter(link => link.first !== a || link.second !== b))
      } else {
        const saved = await api.linkAccounts(a, b)
        onChange([...links, saved])
        setSecond('')
      }
    } catch { setError(true) }
    finally { setBusy(false) }
  }
  return <Section title={t('settings.account_links')}>
    <p className="text-sm">{t('settings.account_links_hint')}</p>
    <ul className="space-y-2">{links.map(({ first: a, second: b }) =>
      <li key={a + ':' + b} className="flex items-center justify-between gap-2 text-sm">
        <span>{label(a)} ↔ {label(b)}</span>
        <button type="button" disabled={busy} className="rounded-lg border p-2"
          onClick={() => change(a, b, true)}>{t('settings.unlink_accounts')}</button>
      </li>)}</ul>
    <form onSubmit={event => { event.preventDefault(); change(first, second, false) }}>
      <fieldset disabled={busy} className="space-y-2">
        <label className="block text-sm">{t('settings.first_account')}
          <select required value={first} onChange={event => { setFirst(event.target.value); setSecond('') }}
            className="block w-full rounded-lg border p-2">
            <option value="">{t('settings.choose_account')}</option>
            {linkable.map(row => <option key={row.key} value={row.key}>{label(row.key)}</option>)}
          </select></label>
        <label className="block text-sm">{t('settings.second_account')}
          <select required disabled={!first} value={second} onChange={event => setSecond(event.target.value)}
            className="block w-full rounded-lg border p-2">
            <option value="">{t('settings.choose_account')}</option>
            {targets.map(row => <option key={row.key} value={row.key}>{label(row.key)}</option>)}
          </select></label>
        <button disabled={!first || !second} className="rounded-lg bg-violet-600 px-3 py-2 text-white disabled:opacity-50">
          {t('settings.link_accounts')}</button>
      </fieldset>
    </form>
    {error && <p role="alert">{t('settings.account_link_error')}</p>}
  </Section>
}
