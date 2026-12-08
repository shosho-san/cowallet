import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import { useFmt } from '../../hooks/useFmt'

export default function PaypalPlan({ tx, disabled, onChanged, t }) {
  const fmt = useFmt()
  const { i18n } = useTranslation()
  const day = iso => new Date(iso + 'T12:00:00').toLocaleDateString(i18n.language)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const plan = tx.paypal_plan
  if (!plan) return null
  const shares = tx.instalment_shares || (tx.instalment_share ? [tx.instalment_share] : [])
  const destination = row => `/months/${row.month_id}?tab=transactions&transaction=${row.id}`
  async function change(loan, purchase) {
    setBusy(true)
    setError(false)
    try { await api.linkPaypalPlan(loan, purchase); await onChanged() }
    catch { setError(true) }
    finally { setBusy(false) }
  }
  return <section className="space-y-2 rounded-xl border p-3">
    <h3 className="font-semibold">{t('paypalPlan.title')}</h3>
    {plan.purchase && <>
      <p>{t('split.purchasePrice', { amount: fmt(plan.purchase.amount / 100) })}</p>
      {plan.loan && <Link className="hit underline" to={destination(plan.purchase)}>{plan.purchase.label} · {fmt(plan.purchase.amount / 100)}</Link>}
      <p>{t('paypalPlan.progress', { count: plan.parts.length, remaining: fmt(plan.remaining / 100) })}</p>
      {(plan.loan ? plan.parts.filter(p => p.id === tx.id) : plan.parts).map(part => {
        const share = shares.find(item => item.id === part.id)
        return <div key={part.id} className="text-sm">
          <p>{t('split.bookedPart', { number: part.slot, amount: fmt(part.amount / 100) })}</p>
          <p>{share ? t('split.claim', { name: share.debtor, amount: fmt(share.claim / 100) }) : t('split.noClaim')}</p>
        </div>
      })}
      <details className="cw-disclosure compact"><summary>{t('paypalPlan.schedule')}</summary>
        <ul className="space-y-2">{plan.parts.map(p => <li key={p.id}>
          <Link className="hit underline" to={destination(p)}>{t('paypalPlan.part', { number: p.slot })} · {day(p.date)} · {fmt(p.amount / 100)}</Link>
          <p className="text-sm">{p.bank ? t('paypalPlan.funded', { bank: p.bank, date: day(p.bank_date) }) : t('paypalPlan.awaitBank')}</p>
        </li>)}{plan.upcoming.map(p => <li key={p.slot} className="text-sm text-slate-600">
          {t('paypalPlan.expected', { number: p.slot })} · {day(p.date)} · {fmt(p.amount / 100)}
        </li>)}</ul>
      </details>
      {plan.loan && <button className="hit underline" disabled={busy || disabled} onClick={() => change(tx.id, null)}>{t('paypalPlan.unlink')}</button>}
    </>}
    {plan.choices.map(c => <div key={c.id} className="border-t py-2">
      <p>{c.label} · {fmt(c.amount / 100)} · {day(c.date)}</p>
      {c.note && <p className="text-sm">{c.note}</p>}
      <button className="cw-primary my-1" disabled={busy || disabled} onClick={() => change(plan.loan ? tx.id : c.id, plan.loan ? c.id : tx.id)}>{t('paypalPlan.link')}</button>
    </div>)}
    {!plan.purchase && !plan.choices.length && <p className="text-sm">{t('paypalPlan.noMatch')}</p>}
    {error && <p role="alert">{t('month_detail.update_failed')}</p>}
  </section>
}
