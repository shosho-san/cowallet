import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import SplitEditor from './SplitEditor'
import AccountTags from './AccountTags'
import CategoryIcon from '../CategoryIcon'
import { transactionListLabel } from './transactions'
import { api } from '../../api'
import { useFmt } from '../../hooks/useFmt'

import { useAuth } from '../../context/AuthContext'
import { balanceLabel } from '../../utils/repaymentLabel'

const control = 'block w-full min-w-0 min-h-11 rounded-xl border bg-white px-3 text-sm'
const button = 'min-h-11 rounded-xl border border-violet-200 px-3 text-sm font-semibold text-violet-800'

export default function ReimbursementsTab({ month, categoriesMap }) {
  const { t } = useTranslation()
  const fmt = useFmt()
  const { user } = useAuth()
  const [data, setData] = useState(null)
  const [error, setError] = useState(false)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState(null)
  const [choices, setChoices] = useState(null)
  const [history, setHistory] = useState(null)
  const [params, setParams] = useSearchParams()
  const [editId, setEditId] = useState(null)
  const [payerFilter, setPayerFilter] = useState(null)
  const editor = useRef(null)
  useEffect(() => {
    if (params.has('split')) {
      setEditId(Number(params.get('split')) || 0)
      const next = new URLSearchParams(params)
      next.delete('split')
      setParams(next, { replace: true })
    }
  }, [params, setParams])
  useEffect(() => {
    if (editId !== null) editor.current?.scrollIntoView?.({ block: 'nearest' })
  }, [editId])
  const requestId = useRef(null)
  const period = [month.year, String(month.month).padStart(2, '0')].join('-')
  const load = useCallback(async () => {
    const report = await api.reimbursements(month.id)
    setData(report)
    setError(false)
  }, [month.id])
  useEffect(() => { load().catch(() => setError(true)) }, [load])

  async function run(action) {
    setBusy(true)
    setError(false)
    try { await action() }
    catch { setError(true) }
    finally { setBusy(false) }
  }
  async function saved(action) {
    await action()
    setForm(null)
    setChoices(null)
    setHistory(null)
    await load()
  }

  const msg = (key, vars) => t('repay.' + key, vars)
  const money = cents => fmt(cents / 100)
  if (!data) return <p role="status">{error ? <button className={button} onClick={() => run(load)}>{t('months.btn_retry')}</button> : '…'}</p>
  const { members, first, second, balance, advances, shares } = data
  const direction = value => balanceLabel(t, user?.userId, data, fmt, value)
  function start(mode) {
    requestId.current = crypto.randomUUID()
    const now = new Date()
    const day = now.getFullYear() === month.year && now.getMonth() + 1 === month.month
      ? now.getDate() : new Date(month.year, month.month, 0).getDate()
    setForm({ mode, matched: '', debtor: balance < 0 ? first : second,
      date: period + '-' + String(day).padStart(2, '0'), amount: '', transfer: '' })
  }
  function change(key, value) {
    requestId.current = crypto.randomUUID()
    setForm(old => ({ ...old, ...(key === 'transfer' ? { matched: '' } : {}), [key]: value }))
  }
  const selectedTransfer = data.transfers.find(tx => String(tx.id) === form?.transfer)
  async function submit(e) {
    e.preventDefault()
    const transfer = selectedTransfer
    if (transfer && form.matched && form.matched !== 'new') {
      await run(() => saved(() => api.associateRepayment(Number(form.matched), transfer.id)))
      return
    }
    const body = transfer ? { debtor: transfer.debtor, cents: transfer.cents, date: transfer.date, transaction_id: transfer.id } :
      { debtor: Number(form.debtor), cents: Math.round(Number(form.amount.replace(',', '.')) * 100), date: form.date }
    await run(() => saved(() => api.recordRepayment({ ...body, request_key: requestId.current, currency: data.currency })))
  }
  const transferLabel = tx => [tx.date, money(tx.cents), members[tx.debtor] + ' → ' + members[tx.recipient],
    tx.label, tx.account, tx.reference].filter(Boolean).join(' · ')
  const plannedLabels = new Map()
  for (const charge of month.charges || []) {
    if (charge.linked_transaction) plannedLabels.set(charge.linked_transaction.id, charge.label)
  }
  const purchaseLabel = row => plannedLabels.get(row.id) || transactionListLabel({ description: row.label })
  const paidTotal = data.payments.reduce((s, p) => s + (p.voided ? 0 : p.cents), 0)

  return <section className="min-w-0 space-y-4">
    {error && <p role="alert" className="text-sm text-red-700">{t('month_detail.update_failed')}</p>}
    <div className="cw-feature">
      <h2>{msg('title')} · {month.label}</h2>
      <p className="mt-2 text-2xl font-semibold"><span className="block text-sm">{msg('closing')}</span>{direction(balance)}</p>
    </div>
    <details className="cw-disclosure space-y-2 break-words"><summary>{t('design.calculation')}</summary>
      <p>{msg('opening')} · {direction(data.opening)}</p>
      {[first, second].filter(Boolean).map((id, i) => <p key={id} className="text-sm">
        <strong>{members[id]}</strong> · {msg('advanced')} {money(advances[i])} · {msg('share')} {money(shares[i])}
      </p>)}
      {second && data.claims_by_payer && [first, second].filter(Boolean).map(id => <button key={id} type="button"
        className="block hit underline text-left" aria-pressed={payerFilter === id}
        onClick={() => setPayerFilter(old => old === id ? null : id)}>
        {t('split.advancedFor', { payer: members[id], debtor: members[id === first ? second : first], amount: money(data.claims_by_payer[id]) })}
      </button>)}
      <p>{msg('total')} <strong>{money(advances[0] + advances[1])}</strong></p>
      <p>{msg('claims')} · {direction(advances[0] - shares[0])}</p>
      <p>{msg('payments')} · {money(paidTotal)}</p>
      {data.global_balance !== balance && <p>{msg('global')} · {direction(data.global_balance)}</p>}
    </details>

    {second && <div ref={editor}>
      {editId === null ? <button className={button} onClick={() => setEditId(0)}>{t('split.edit')}</button> :
        <SplitEditor key={editId} purchaseLabel={purchaseLabel} report={data} initialId={editId} money={money} direction={direction}
          onClose={() => setEditId(null)} onSaved={async () => { await load(); setEditId(null) }} />}
    </div>}
    {second && <fieldset disabled={busy} className="space-y-2 min-w-0">
      <div className="flex flex-wrap gap-2">
        <button className={button} onClick={() => start('manual')}>{msg('record')}</button>
        <button className={button} onClick={() => start('bank')}>{msg('link')}</button>
      </div>
      {form && <form onSubmit={submit} className="min-w-0 space-y-2 rounded-xl border bg-white p-3">
        {form.mode === 'bank' ? <label className="block text-sm">{msg('bankTransfer')}
          <select className={control} required value={form.transfer} onChange={e => change('transfer', e.target.value)}>
            <option value="">{msg(data.transfers.length ? 'choose' : 'noTransfers')}</option>
            {data.transfers.map(tx => <option value={tx.id} key={tx.id}>{transferLabel(tx)}</option>)}
          </select></label> : <>
          <label className="block text-sm">{msg('from')}<select className={control} value={form.debtor} onChange={e => change('debtor', e.target.value)}>
            {[first, second].map(id => <option key={id} value={id}>{members[id]}</option>)}
          </select></label>
          <label className="block text-sm">{msg('amount')} ({data.currency})
            <input className={control} required inputMode="decimal" pattern="[0-9]+([.,][0-9]{1,2})?" value={form.amount}
              onChange={e => change('amount', e.target.value)} /></label>
          <label className="block text-sm">{msg('date')}<input className={control} type="date" required min={period + '-01'}
            max={period + '-' + new Date(month.year, month.month, 0).getDate()} value={form.date} onChange={e => change('date', e.target.value)} /></label>
        </>}
        {selectedTransfer?.possible_payments?.length > 0 && <label className="block text-sm">{msg('possiblePayment')}
          <select className={control} required value={form.matched} onChange={e => change('matched', e.target.value)}>
            <option value="">{msg('choosePayment')}</option>
            {selectedTransfer.possible_payments.map(id => <option key={id} value={id}>{msg('existingPayment', { id })}</option>)}
            <option value="new">{msg('separatePayment')}</option>
          </select></label>}
        <div className="flex flex-wrap gap-2">
          <button className={button} disabled={form.mode === 'bank' ? !form.transfer : !(Number(form.amount.replace(',', '.')) > 0)}>{msg('save')}</button>
          <button className={button} type="button" onClick={() => setForm(null)}>{t('month_detail.cancel')}</button>
        </div>
      </form>}
    </fieldset>}

    <div className="rounded-2xl border bg-white p-4">
      <h3 className="font-bold">{msg('purchases')}</h3>
      {data.purchases.length === 0 && <p className="text-sm text-slate-600">{msg('noPurchases')}</p>}
      {payerFilter && <button className={button} onClick={() => setPayerFilter(null)}>{t('split.clearFilter', { name: members[payerFilter] })}</button>}
      {data.purchases.filter(p => !payerFilter || p.payer === payerFilter).map(p => <div key={p.id}><Link to={'/months/' + p.month_id + '?tab=transactions&transaction=' + p.id}
        className="block py-2 border-b last:border-0 text-sm break-words">
        <span className="flex flex-wrap items-baseline justify-between gap-x-2">
          <strong className="min-w-0">{purchaseLabel(p) || t('month_detail.missing_merchant')}</strong>
          <strong className="whitespace-nowrap tabular-nums">{money(p.net)}</strong>
        </span>
        <span className="my-1 flex flex-wrap items-center gap-1">
          <span className="inline-flex max-w-full items-center gap-1 rounded-full border bg-slate-50 px-2 py-0.5 text-xs">
            {p.category && <CategoryIcon compact name={p.category} category={categoriesMap?.get(p.category)} />}
            {p.category || t('month_detail.to_categorize_chip')}
          </span>
          <AccountTags bank={p.bank_display_name} owner={members[p.payer]} shared={!p.beneficiary} beneficiary={members[p.beneficiary]} t={t} />
          <span className="rounded-full border px-2 py-0.5 text-xs">{msg(p.state)}</span>
        </span>
        <span className="text-slate-600">{p.date} · {p.percent}/{100-p.percent} · {msg('left')} {money(p.remaining)}</span>
        {p.offset > 0 && <span className="block text-xs text-slate-600">{msg('offset')} · {money(p.offset)}</span>}
      </Link>
        {data.editable?.some(item => item.id === p.id) && <button className="hit underline text-sm" onClick={() => setEditId(p.id)}>{t('split.edit')}</button>}
      </div>)}
      {data.refunds.map(r => <p key={r.id} className="text-sm">{msg('merchantRefund')} · −{money(r.cents)}</p>)}
    </div>

    <fieldset disabled={busy} className="min-w-0 rounded-2xl border bg-white p-4 space-y-2">
      <h3 className="font-bold">{msg('payments')}</h3>
      {data.payments.map(p => <div key={p.id} className="py-2 border-b last:border-0 text-sm break-words space-y-1">
        <p>{p.date} · {members[p.debtor]} → {members[p.recipient]} · <strong>{money(p.cents)}</strong> {p.voided && msg('voided')}</p>
        {p.allocations?.length > 0 && <details>
          <summary className="py-2 cursor-pointer">{msg('allocated')} · {money(p.allocations.reduce((sum, a) => sum + a.cents, 0))}</summary>
          {p.allocations.map(a => <p key={a.purchase}>{a.label || a.purchase} · {money(a.cents)}</p>)}
        </details>}
        {!p.voided && <div className="flex flex-wrap gap-2">
          {p.transfer_key ? <button className={button} onClick={() => run(() => saved(() => api.associateRepayment(p.id, null)))}>{msg('unlink')}</button> :
            <button className={button} onClick={() => run(async () => setChoices({ id: p.id, rows: await api.repaymentCandidates(p.id) }))}>{msg('link')}</button>}
          <button className={button} onClick={() => { if (window.confirm(msg('confirmVoid'))) run(() => saved(() => api.voidRepayment(p.id))) }}>{msg('void')}</button>
        </div>}
        {choices?.id === p.id && <div className="space-y-1">{!choices.rows.length && msg('noTransfers')}
          {choices.rows.map(tx => <button key={tx.id} className={button} onClick={() => run(() => saved(() => api.associateRepayment(p.id, tx.id)))}>
            {transferLabel(tx)}</button>)}</div>}
      </div>)}
      <button className={button} aria-expanded={Boolean(history)} onClick={() => history ? setHistory(null) :
        run(async () => setHistory(await api.repaymentHistory(period)))}>{msg('history')}</button>
      {history?.map(e => <p key={e.id} className="text-sm break-words">{e.at.slice(0, 10)} · {members[e.actor]} · {msg(e.action)}
        {e.details.cents != null && ' · ' + money(e.details.cents)}
        {e.details.label && ' · ' + e.details.label}
        {e.details.after?.expense_beneficiary_id && ' · ' + msg('forMember', { name: members[e.details.after.expense_beneficiary_id] })}
        {!e.details.after?.expense_beneficiary_id && Object.hasOwn(e.details.after || {}, 'expense_type') && ' · ' + msg(e.details.after.expense_type || 'inherit')}
        {Object.hasOwn(e.details.after || {}, 'expense_share') && ' · ' + (e.details.after.expense_share == null ? msg('inherit') : e.details.after.expense_share + '%')}</p>)}
    </fieldset>
  </section>
}
