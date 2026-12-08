import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import Section from './Section'

function accountLabels(accounts, members) {
  const names = accounts.map(account => {
    const member = members.find(person => String(person.id) === String(
      account.profile === 'auto' ? account.source_user_id : account.profile))
    const custom = account.nickname?.trim()
    if (custom && custom !== account.provider) return custom
    return [...new Set([account.provider, account.name, member?.name].filter(Boolean))].join(' · ')
  })
  return new Map(accounts.map((account, index) => {
    const name = names[index]
    const duplicate = names.indexOf(name) !== names.lastIndexOf(name)
    return [account.key, duplicate ? name + ' · #' + (account.live_id || account.key) : name]
  }))
}

function AccountSelect({ label, value, options, names, onChange, placeholder, disabled = false }) {
  return <label className="block text-sm font-medium">{label}
    <select required disabled={disabled} value={value} onChange={event => onChange(event.target.value)}
      className="mt-1 block w-full min-w-0 rounded-lg border p-2">
      <option value="">{placeholder}</option>
      {options.map(row => <option key={row.key} value={row.key}>{names.get(row.key)}</option>)}
    </select>
  </label>
}

export default function AccountLinks({ accounts, members, links, onChange }) {
  const { t } = useTranslation()
  const banks = accounts.filter(row => row.linkable && !row.wallet)
  const wallets = accounts.filter(row => row.linkable && row.wallet)
  const names = accountLabels(accounts, members)
  function newRule(type) {
    return { type, first: type === 'paypal' && wallets.length === 1 ? wallets[0].key : '', second: '', previous: null }
  }
  const canCreate = banks.length > 0 && (wallets.length > 0 || banks.length >= 2)
  const [form, setForm] = useState(() => links.length || !canCreate ? null : newRule(wallets.length ? 'paypal' : 'transfer'))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  function open(next) {
    setError('')
    setForm(next)
  }
  function ruleView(link) {
    const wallet = accounts.find(row => row.wallet && (row.key === link.first || row.key === link.second))
    if (wallet) return { type: 'paypal', first: wallet.key, second: wallet.key === link.first ? link.second : link.first }
    return { type: 'transfer', first: link.first, second: link.second }
  }
  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await api.linkAccounts(form.first, form.second)
      const saved = [...links.filter(link => link.first !== result.first || link.second !== result.second), result]
      if (form.previous) {
        try {
          await api.unlinkAccounts(form.previous.first, form.previous.second)
        } catch {
          onChange(saved)
          setForm(null)
          setError('settings.both_rules_saved')
          return
        }
      }
      onChange(saved.filter(link => link !== form.previous))
      setForm(null)
      // Removing the old funding account can disambiguate existing bookings.
      if (form.previous) {
        try { await api.linkAccounts(result.first, result.second) }
        catch { setError('settings.rule_rescan_pending') }
      }
    } catch { setError('settings.account_link_error') }
    finally { setBusy(false) }
  }
  async function remove(link) {
    setBusy(true)
    setError('')
    try {
      await api.unlinkAccounts(link.first, link.second)
      onChange(links.filter(row => row !== link))
      setForm(null)
    } catch { setError('settings.account_link_error') }
    finally { setBusy(false) }
  }
  const paypal = form?.type === 'paypal'
  const targets = banks.filter(row => row.key !== form?.first && !links.some(link =>
    link !== form?.previous && [link.first, link.second].includes(form?.first)
      && [link.first, link.second].includes(row.key)))
  const original = form?.previous && ruleView(form.previous)
  const unchanged = original && (original.first === form.first && original.second === form.second
    || !paypal && original.first === form.second && original.second === form.first)
  const canSave = form?.first && targets.some(row => row.key === form.second) && !unchanged
  return <Section title={t('settings.account_links')}>
    {!canCreate && !links.length && <p className="text-sm">{t('settings.rule_needs_accounts')}</p>}
    <div aria-live="polite" className="space-y-3">
      {links.map(link => {
        const rule = ruleView(link)
        if (link === form?.previous) return null
        return <article key={link.first + ':' + link.second} className="rounded-xl border p-3">
          <p className="text-sm font-semibold">✓ {t('settings.rule_active')}</p>
          <p className="mt-1 font-semibold">{t('settings.' + rule.type + '_rule', {
            first: names.get(rule.first), second: names.get(rule.second),
          })}</p>
          <p className="mt-1 text-sm">{t('settings.rule_scope')}</p>
          <div className="mt-2 flex flex-wrap gap-4 text-sm">
            <button type="button" disabled={busy} className="underline" onClick={() => open({ ...rule, previous: link })}>
              {t('month_detail.edit')}</button>
            <button type="button" disabled={busy} className="underline" onClick={() => remove(link)}>
              {t('settings.unlink_accounts')}</button>
          </div>
        </article>
      })}
    </div>
    {form && <form onSubmit={save}>
      <fieldset disabled={busy} className="space-y-3">
        <legend className="mb-2 font-semibold">{t(paypal ? 'settings.paypal_question' : 'settings.transfer_question')}</legend>
        <AccountSelect label={t(paypal ? 'settings.wallet_account' : 'settings.first_account')}
          value={form.first} options={paypal ? wallets : banks} names={names} placeholder={t('settings.choose_account')}
          onChange={first => setForm({ ...form, first, second: '' })} />
        <AccountSelect label={t(paypal ? 'settings.funding_account' : 'settings.second_account')}
          value={form.second} disabled={!form.first} options={targets} names={names} placeholder={t('settings.choose_account')}
          onChange={second => setForm({ ...form, second })} />
        {form.first && form.second && <p className="rounded-lg bg-slate-50 p-3 text-sm" aria-live="polite">
          {t('settings.' + form.type + '_preview', { first: names.get(form.first), second: names.get(form.second) })}
        </p>}
        <div className="flex items-center gap-4">
          <button disabled={!canSave} className="rounded-lg bg-violet-600 px-3 py-2 text-white disabled:opacity-50">
            {t('settings.save_rule')}</button>
          {(links.length > 0 || form.previous) && <button type="button" onClick={() => open(null)}>
            {t('month_detail.cancel')}</button>}
        </div>
      </fieldset>
    </form>}
    {form?.type !== 'paypal' && wallets.length > 0 && banks.length > 0 && <button type="button" disabled={busy}
      onClick={() => open(newRule('paypal'))} className="block text-left text-sm underline">{t('settings.add_paypal_rule')}</button>}
    {form?.type !== 'transfer' && banks.length >= 2 && <button type="button" disabled={busy}
      onClick={() => open(newRule('transfer'))} className="block text-left text-sm underline">{t('settings.add_transfer_rule')}</button>}
    {error && <p role="alert">{t(error)}</p>}
  </Section>
}
