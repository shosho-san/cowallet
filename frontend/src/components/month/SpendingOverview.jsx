import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useFmt } from '../../hooks/useFmt'
import { mandateHints } from './sepa'
import { dayLabel, transactionListLabel, txDay } from './transactions'

function accountScope(row) {
  if (row.is_joint_account) return 'joint'
  return row.payer_id == null ? 'unassigned' : String(row.payer_id)
}

export default function SpendingOverview({ month, data, userId, forecast, children, stationery = false }) {
  const { t, i18n } = useTranslation()
  const fmt = useFmt()
  const [selected, setSelected] = useState('')
  const [detail, setDetail] = useState(false)
  const [noEffect, setNoEffect] = useState(false)
  const scope = selected || (data.members[userId] ? String(userId) : 'unassigned')
  const rows = data.rows.filter(row => scope === 'all' || accountScope(row) === scope)
    .sort((a, b) => (txDay(b) || '').localeCompare(txDay(a) || '') || b.id - a.id)
  const contribution = forecast?.members?.find(member => String(member.id) === scope)
  const mandates = mandateHints(rows)
  let gross = 0, credits = 0, donations = 0
  const creditCategories = new Map()
  for (const row of rows) {
    gross += Math.max(0, row.spending_cents)
    credits += Math.max(0, -row.spending_cents)
    if (row.spending_cents < 0) {
      const name = row.category || t('month_detail.to_categorize_chip')
      creditCategories.set(name, (creditCategories.get(name) || 0) - row.spending_cents)
    }
    if (row.spending_reason === 'donation') donations += row.spending_cents
  }
  const visible = detail ? rows.filter(row => !noEffect || !row.spending_cents) : rows.slice(0, 5)
  function showDetail(value) {
    setDetail(value)
    setNoEffect(false)
  }
  const amount = fmt((gross - credits) / 100)
  const content = <section className="space-y-3">
    <label className="block font-semibold">{t('net.accounts')}
      <select value={scope} onChange={event => { setSelected(event.target.value); setNoEffect(false) }}
        className="ml-2 max-w-full rounded-lg border p-2">
        {Object.entries(data.members).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        <option value="joint">{t('net.joint')}</option>
        {(scope === 'unassigned' || data.rows.some(row => accountScope(row) === 'unassigned')) && <option value="unassigned">{t('net.unassigned')}</option>}
        <option value="all">{t('net.household')}</option>
      </select>
    </label>
    {!stationery && <div className="cw-feature">
      <h2>{t('net.title')}</h2><p className="cw-number">{amount}</p><p>{month.label}</p>
    </div>}
    <dl className="cw-disclosure space-y-2">
      <div className="flex items-start justify-between gap-3"><dt>{t('net.gross')}</dt><dd>{fmt(gross / 100)}</dd></div>
      {donations > 0 && <div className="flex justify-between gap-3 pl-3 text-sm"><dt>{t('net.includingGifts')}</dt><dd>{fmt(donations / 100)}</dd></div>}
      <div className="flex items-start justify-between gap-3"><dt>{t('net.credits')}</dt><dd>{fmt(credits ? -credits / 100 : 0)}</dd></div>
    </dl>
    {credits > 0 && <details className="cw-disclosure"><summary>{t('split.creditDetail')}</summary>
      {Array.from(creditCategories, ([name, value]) => <p key={name}>{name} · {fmt(value / 100)}</p>)}
    </details>}
    {contribution && <section className="cw-disclosure space-y-1">
      <h2 className="font-semibold">{t('net.contribution', { name: contribution.name })}</h2>
      <p>{t('net.contributionPaid', { paid: fmt(contribution.received / 100), planned: fmt(contribution.planned / 100) })}</p>
      <p className="font-semibold">{t('net.contributionDue', {
        amount: fmt(Math.max(0, contribution.planned - contribution.received) / 100),
      })}</p>
      {contribution.debit_seen && contribution.received < contribution.planned && <p className="text-sm">{t('net.awaiting')}</p>}
    </section>}
    {children}
    <div className="flex items-center justify-between gap-2">
      <h2 className="cw-title">{t(detail ? 'net.detail' : 'design.recent')}</h2>
      <button className="hit text-sm underline" onClick={() => showDetail(!detail)}>
        {detail ? t('net.close') : t('net.view', { count: rows.length })}</button>
    </div>
    {detail && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={noEffect}
      onChange={event => setNoEffect(event.target.checked)} />{t('net.onlyZero')}</label>}
    {visible.length > 0 && <p className="text-right text-sm">{t('net.effect')}</p>}
    {!visible.length && <p className="text-sm">{t('net.empty')}</p>}
    {visible.map(row => {
      const value = row.spending_cents
      const label = transactionListLabel(row) || t('month_detail.missing_merchant')
      const parent = row.purchase_label
      const reason = parent && row.spending_reason === 'instalment' ? t('net.linkedTo', { parent }) : t('net.' + row.spending_reason)
      return <Link key={row.id} className="cw-ledger" to={`/months/${month.id}?tab=transactions&transaction=${row.id}`}>
        <div className="min-w-0"><strong className="block break-words">{label}</strong>
          <small>{[dayLabel(txDay(row), i18n.language, t('month_detail.missing_date')), row.bank_display_name,
            row.is_joint_account ? t('net.joint') : row.payer_name,
            mandates.has(row.id) && t('sepa.mandateShort', { ref: mandates.get(row.id) })].filter(Boolean).join(' · ')}</small>
          {row.mandate_note && <p className="break-words text-sm">{row.mandate_note}</p>}
          <p className="text-sm">{reason}{detail && row.spending_reason === 'instalment' ? ' · ' + fmt(Math.abs(row.amount)) : ''}</p>
          {detail && row.spending_reason === 'donation' && <small>{t('net.taxReceipt')}</small>}
        </div><strong className="whitespace-nowrap">{value > 0 ? '+' : ''}{fmt(value / 100)}</strong>
      </Link>
    })}
  </section>
  if (!stationery) return content
  return <details className="cw-paper-spending">
    <summary>
      <span><strong className="cw-title block">{t('net.monthlyTitle')}</strong>
        <span className="cw-number block">{amount}</span></span>
      <span className="cw-paper-chevron" aria-hidden="true">›</span>
    </summary>
    {content}
  </details>
}
