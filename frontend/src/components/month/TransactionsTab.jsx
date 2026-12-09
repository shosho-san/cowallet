import { mandateHints } from './sepa'
import JointForecast from './JointForecast'
import AccountTags from './AccountTags'
import CategoryIcon from '../CategoryIcon'
import { useState, useEffect, useCallback, useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useFmt } from '../../hooks/useFmt'
import { useArm } from '../../hooks/useArm'
import BudgetVsActualCard from './BudgetVsActualCard'
import PaypalDetail from './PaypalDetail'
import TransactionSheet from './TransactionSheet'
import { transactionListLabel, txKind, txDay, dayLabel } from './transactions'

// ── Transactions tab ───────────────────────────────────────────────────────────
export default function TransactionsTab({ monthId, month, bva, onBvaChange, onUncategorizedChange, categoriesMap, categories, onImport, t }) {
  const fmt = useFmt()
  const { i18n } = useTranslation()
  const [transactions, setTx]   = useState([])
  const mandates = useMemo(() => mandateHints(transactions), [transactions])
  const [loading,      setLoad] = useState(true)
  const [loadError,    setLoadError] = useState(false)
  const [applying, setApplying] = useState(false)
  const [showParts, setShowParts] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [expenseFilters, setExpenseFilters] = useState({})
  const [query, setQuery] = useState('')
  const [selection, setSelection] = useState(null)
  const [openTx,       setOpenTx] = useState(null)
  const [filter,       setFilter] = useState('all')   // 'all' | 'todo'
  const [showBva,      setShowBva] = useState(false)
  const [armedAll, confirmAll]     = useArm()
  const [searchParams, setSearchParams] = useSearchParams()
  const autoCount = parseInt(searchParams.get('auto') || '0')
  // Catégorie filtrée, gardée dans l'adresse (retour arrière, rafraîchissement) ; changer de mois la retire
  const cat = searchParams.get('cat')

  function selectCat(name) {
    const p = new URLSearchParams(searchParams)
    if (name) { p.set('cat', name); p.set('tab', 'transactions') } else p.delete('cat')
    setSearchParams(p, { replace: true })
  }

  const load = useCallback(async () => {
    try {
      const [txs, bvaData] = await Promise.all([
        api.getMonthTransactions(monthId),
        api.getBudgetVsActual(monthId),
      ])
      setTx(txs)
      onBvaChange(bvaData)
      onUncategorizedChange?.(txs.filter(tx => !tx.outside_budget && !tx.category && !(tx.paypal_plan?.loan && tx.paypal_plan.purchase)).length)
      setLoadError(false)
    } catch {
      setLoadError(true)
    } finally {
      setLoad(false)
    }
  }, [monthId, onBvaChange, onUncategorizedChange])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    const recordId = searchParams.get('transaction')
    if (!recordId || loading || loadError) return
    const record = transactions.find(item => String(item.id) === recordId)
    if (record) setOpenTx(record)
    const next = new URLSearchParams(searchParams)
    next.delete('transaction')
    setSearchParams(next, { replace: true })
  }, [transactions, loading, loadError, searchParams, setSearchParams])


  // fields : { category }, { note } ou les deux (la fenêtre envoie la note seulement si elle a changé)
  async function handleSave(tx, fields) {
    try {
      await api.updateTransaction(tx.id, fields)
      setOpenTx(null)
      setFeedback('')
      await load()
    } catch {
      setFeedback(t('month_detail.update_failed'))
    }
  }

  async function applyRules() {
    setApplying(true)
    try {
      const result = await api.categorizeMonth(monthId)
      setFeedback(t('month_detail.rules_result', { total: result.categorized }))
      await load()
    } catch {
      setFeedback(t('month_detail.update_failed'))
    } finally {
      setApplying(false)
    }
  }

  async function completePaypal(fields) {
    await api.completePaypal(openTx.id, fields)
    setOpenTx(null)
    await load()
  }

  async function matchTransaction(candidateId, match) {
    try {
      await match(openTx.id, candidateId)
      setOpenTx(null)
      setFeedback('')
    } catch {
      setOpenTx(null)
      setFeedback(t('month_detail.update_failed'))
    }
    await load()
  }

  async function handleDelete(tx) {
    setOpenTx(null)
    await api.deleteTransaction(tx.id)
    await load()
  }

  async function handleDeleteAll() {
    if (!confirmAll('all')) return
    // Liste rechargée même si une suppression échoue : on voit ce qui reste
    await Promise.allSettled(transactions.map(tx => api.deleteTransaction(tx.id)))
    await load()
  }

  if (loading) return (
    <div className="flex justify-center py-10">
      <div className="w-6 h-6 border-4 border-violet-200 border-t-violet-600 rounded-full animate-spin" />
    </div>
  )

  if (loadError) return (
    <div className="bg-white rounded-2xl border border-slate-100 p-6 text-center space-y-3">
      <p className="font-semibold text-slate-800">{t('month_detail.tx_load_error')}</p>
      <p className="text-sm text-slate-500">{t('months.load_error_hint')}</p>
      <button onClick={() => { setLoad(true); load() }}
        className="px-5 py-2.5 rounded-xl bg-violet-600 text-white text-sm font-semibold active:bg-violet-700 transition">
        {t('months.btn_retry')}
      </button>
    </div>
  )

  const regular = transactions.filter(tx => !tx.outside_budget)
  const outside = transactions.filter(tx => tx.outside_budget)
  const unclassified = regular.filter(tx => !tx.category && !(tx.paypal_plan?.loan && tx.paypal_plan.purchase))
  const todo = unclassified.length
  const baseRows = cat ? regular.filter(tx => tx.category === cat)
    : filter === 'outside' ? outside : filter === 'todo' ? unclassified : regular
  const normalize = value => String(value ?? '').toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  const terms = normalize(query).trim().split(/\s+/).filter(Boolean)
  const matchingRows = !terms.length ? baseRows : baseRows.filter(tx => {
    const text = normalize([transactionListLabel(tx), tx.description, tx.detail, tx.bank_details?.remittance_information, tx.note, tx.mandate_note, tx.category, tx.bank_display_name, tx.account_name,
      tx.paypal_plan?.purchase?.label, tx.payer_name, tx.beneficiary_name, tx.date, tx.purchase_date, tx.budget_detail, fmt(Math.abs(tx.amount)), tx.amount].join(' '))
    return terms.every(term => text.includes(term))
  })
  const filtered = matchingRows.filter(tx => Object.entries(expenseFilters).every(([key, value]) => !value || ((key !== 'effective_type' || tx.purchase) && String(tx[key]) === value)))
  const isPart = tx => Boolean(tx.paypal_plan?.loan && tx.paypal_plan.purchase)
  const ids = new Set(filtered.map(tx => tx.id))
  const shown = filtered.filter(tx => !isPart(tx) || showParts || terms.length || !ids.has(tx.paypal_plan.purchase.id))
  const sumExpenses = rows => rows.reduce((sum, tx) => sum + (isPart(tx) ? 0 : tx.amount), 0)
  const payers = [...new Map(transactions.filter(tx => tx.payer_id).map(tx => [tx.payer_id, tx.payer_name])).entries()]
  async function classify(type) {
    const ids = shown.filter(tx => selection.includes(tx.id)).map(tx => tx.id)
    if (!ids.length) return
    setApplying(true)
    try { await api.classifyExpenses(ids, type); setSelection(null); setFeedback(''); await load() }
    catch { setFeedback(t('month_detail.update_failed')) }
    finally { setApplying(false) }
  }
  const visibleSelected = selection && shown.filter(tx => selection.includes(tx.id))
  const catTotal = Math.round(sumExpenses(shown) * 100) / 100
  const catColor = cat ? (categoriesMap.get(cat)?.color ?? '#94a3b8') : null
  // Regroupées par jour, le plus récent en premier (la liste arrive déjà triée)
  const days = []
  for (const tx of [...shown].sort((a, b) => txDay(b).localeCompare(txDay(a)))) {
    const last = days[days.length - 1]
    if (last && last.date === txDay(tx)) last.txs.push(tx)
    else days.push({ date: txDay(tx), txs: [tx] })
  }
  const spending = bva?.category_spending

  return (
    <div className="space-y-3">
      <div className="space-y-2">
        <input type="search" value={query} onChange={event => setQuery(event.target.value)}
          aria-label={t('month_detail.filter')} placeholder={t('month_detail.filter')} className="cw-search w-full" />
        <Link className="hit text-sm underline" to={'/search' + (query ? '?q=' + encodeURIComponent(query) : '')}>{t('design.searchAll')} →</Link>
      </div>
      <JointForecast monthId={monthId} value={bva?.joint_forecast} />
      {/* Dépenses nettes par catégorie et titulaire du compte */}
      {Boolean(spending?.rows.length) && (
        showBva ? (
          <div className="space-y-2">
            <button onClick={() => setShowBva(false)} className="w-full flex items-center justify-between px-1 text-sm font-semibold text-violet-700">
              {t('month_detail.hide_by_category')}
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.4} stroke="currentColor" className="w-4 h-4" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M6 15l6-6 6 6" /></svg>
            </button>
            <BudgetVsActualCard spending={spending} selected={cat}
              onSelect={name => { setFilter('all'); selectCat(name === cat ? null : name); setShowBva(false) }}
              onSelectTodo={() => { setFilter('todo'); selectCat(null); setShowBva(false) }} />
          </div>
        ) : (
          <button onClick={() => setShowBva(true)} className="w-full bg-white border border-slate-200 rounded-2xl px-4 py-3 flex items-center gap-3 text-left active:bg-slate-50 transition">
            <span className="flex-1 min-w-0">
              <span className="block text-sm font-semibold text-slate-800">{t('month_detail.by_category')}</span>
              <span className="block text-xs text-slate-500 tabular-nums">{t('month_detail.actual_estimated_short', { amount: fmt(Object.values(spending.totals).reduce((sum, value) => sum + value, 0) / 100) })}</span>
            </span>
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.2} stroke="currentColor" className="w-4 h-4 text-slate-400 shrink-0" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M6 9l6 6 6-6" /></svg>
          </button>
        )
      )}

      {autoCount > 0 && (
        <div className="flex items-center gap-2 bg-violet-50 border border-violet-100 text-violet-700 text-sm px-4 py-3 rounded-xl">
          <span>{t('month_detail.auto_categorized', { count: autoCount })}</span>
          <button onClick={() => { searchParams.delete('auto'); setSearchParams(searchParams) }} aria-label={t('month_detail.cancel')} className="hit ml-auto text-violet-400 hover:text-violet-600">✕</button>
        </div>
      )}

      {feedback && <p role="status" className="text-sm text-slate-700">{feedback}</p>}
      {todo > 0 && <button type="button" disabled={applying} onClick={applyRules}
        className="min-h-11 px-3 rounded-xl text-sm font-semibold text-violet-700 bg-violet-50 disabled:opacity-50">
        {t('month_detail.apply_rules')}
      </button>}
      {Boolean(bva?.income) && <p className="text-sm text-slate-700">
        {t('month_detail.group_income')} <strong>{fmt(bva.income)}</strong>
      </p>}
      {/* Filtre et import */}
      <div className="flex items-start gap-2">
        <div role="group" aria-label={t('month_detail.filter')} className="flex-1 flex flex-wrap gap-2 min-w-0">
          <button onClick={() => { setFilter('all'); selectCat(null) }} aria-pressed={filter === 'all' && !cat}
            className={`h-10 px-3.5 rounded-full text-sm font-semibold whitespace-nowrap transition ${filter === 'all' && !cat ? 'bg-slate-800 text-white' : 'bg-white border border-slate-200 text-slate-600'}`}>
            {t('dashboard.regular', { count: regular.length })}
          </button>
          {(outside.length > 0 || filter === 'outside') && (
            <button type="button" onClick={() => { setFilter('outside'); setSelection(null); selectCat(null) }}
              aria-pressed={filter === 'outside' && !cat}
              className="h-10 rounded-full border border-slate-200 px-3 text-sm font-semibold aria-pressed:bg-slate-800 aria-pressed:text-white">
              {t('dashboard.filter', { count: outside.length })}
            </button>
          )}
          {todo > 0 && (
            <button onClick={() => { setFilter(filter === 'todo' ? 'all' : 'todo'); selectCat(null) }} aria-pressed={filter === 'todo' && !cat}
              className={`h-10 px-3.5 rounded-full text-sm font-semibold whitespace-nowrap transition ${filter === 'todo' && !cat ? 'bg-amber-500 text-white' : 'bg-amber-50 border border-amber-300 text-amber-800'}`}>
              {t('month_detail.filter_todo', { count: todo })}
            </button>
          )}
          {cat && (
            <button onClick={() => selectCat(null)} aria-label={t('month_detail.filter_cat_clear', { category: cat })}
              className="h-10 max-w-full px-3.5 rounded-full text-sm font-semibold bg-violet-600 text-white inline-flex items-center gap-1.5 transition active:bg-violet-700">
              <span className="w-2.5 h-2.5 rounded-full ring-2 ring-white/80 shrink-0" style={{ backgroundColor: catColor }} />
              <span className="truncate">{cat}</span>
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.6} stroke="currentColor" className="w-3.5 h-3.5 shrink-0" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M6 6l12 12M18 6L6 18" /></svg>
            </button>
          )}
        </div>
        <button onClick={onImport} aria-label={t('month_detail.import_bank')} title={t('month_detail.import_bank')}
          className="w-11 h-11 rounded-full bg-violet-600 text-white flex items-center justify-center shrink-0 active:bg-violet-700 transition shadow-sm shadow-violet-200">
          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.2} stroke="currentColor" className="w-5 h-5" aria-hidden="true">
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v11M7 10l5 5 5-5M5 20h14" />
          </svg>
        </button>
      </div>

      {transactions.some(isPart) && <label className="flex items-center gap-2 min-h-11 text-sm">
        <input type="checkbox" checked={showParts} onChange={e => setShowParts(e.target.checked)} />
        {t('paypalPlan.showParts')}</label>}
      {transactions.length > 0 && <details className="bg-white border rounded-xl px-3 py-2">
        <summary className="min-h-8 cursor-pointer font-medium text-sm">{t('repay.filters')}</summary>
        <div className="grid gap-2 pt-2 sm:grid-cols-3">
          {[
            ['effective_type', 'type', ['personal', 'shared'].map(k => [k, t('repay.' + k)])],
            ['payer_id', 'payer', payers],
            ['state', 'state', ['due', 'partial', 'settled'].map(k => [k, t('repay.' + k)])],
          ].map(([field, label, options]) => <label key={field} className="min-w-0 text-sm">{t('repay.' + label)}
            <select aria-label={t('repay.' + label)} className="block w-full min-h-11 rounded-xl border px-2" value={expenseFilters[field] || ''}
              onChange={e => setExpenseFilters(old => ({ ...old, [field]: e.target.value }))}>
              <option value="">{t('repay.all')}</option>
              {options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select></label>)}
        </div>
        <button className="min-h-11 text-sm font-semibold text-violet-800" onClick={() => setSelection(selection ? null : [])}>
          {t(selection ? 'month_detail.cancel' : 'repay.select')}</button>
      </details>}
      {selection && <fieldset disabled={applying} className="flex flex-wrap gap-2 text-sm">
        <button className="min-h-11 px-2 border rounded-xl" onClick={() => setSelection(shown.filter(tx => tx.purchase).map(tx => tx.id))}>{t('repay.selectAll')}</button>
        {['shared', 'personal'].map(k => <button key={k} className="min-h-11 rounded-xl bg-violet-50 px-3 disabled:opacity-50"
          disabled={!visibleSelected.length} onClick={() => classify(k)}>{t('repay.mark_' + k)} ({visibleSelected.length})</button>)}
      </fieldset>}
      {/* Total des opérations affichées pour la catégorie */}
      {cat && transactions.length > 0 && (
        <p className="px-1 text-sm text-slate-600 tabular-nums">
          {t('month_detail.cat_count', { count: shown.length })}
          {' · '}
          <strong>{fmt(catTotal)}</strong>
        </p>
      )}

      {transactions.length === 0 ? (
        <div className="bg-white rounded-2xl p-8 text-center border border-dashed border-slate-200">
          <p className="font-semibold text-slate-700 mb-1">{t('month_detail.no_transactions')}</p>
          <p className="text-slate-500 text-sm">{t('month_detail.no_transactions_hint')}</p>
        </div>
      ) : cat && shown.length === 0 ? (
        <div className="bg-white rounded-2xl p-6 text-center border border-dashed border-slate-200">
          <p className="text-sm text-slate-600">{t('month_detail.cat_empty', { category: cat })}</p>
        </div>
      ) : (
        days.map(day => (
          <section key={day.date} className="space-y-1.5">
            <h3 className="flex justify-between px-1 pt-1 text-xs font-bold tracking-wide text-slate-500 uppercase">
              <span>{dayLabel(day.date, i18n.language, t('month_detail.missing_date'))}</span>
              <span className="tabular-nums">{fmt(sumExpenses(day.txs))}</span>
            </h3>
            <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden divide-y divide-slate-100">
              {day.txs.map(tx => {
                const cat = tx.category ? categoriesMap.get(tx.category) : null
                const title = transactionListLabel(tx)
                const owner = tx.is_joint_account ? t('month_detail.joint_account_tag') : tx.user_tag || tx.card_owner
                const kind = txKind(tx)
                return (
                  <button key={tx.id} aria-pressed={selection ? selection.includes(tx.id) : undefined}
                    disabled={Boolean(selection && !tx.purchase)}
                    onClick={() => selection ? setSelection(old => old.includes(tx.id) ? old.filter(id => id !== tx.id) : [...old, tx.id]) : setOpenTx(tx)}
                    className={`w-full px-4 py-3 flex items-start gap-3 text-left transition active:bg-violet-50 ${tx.category ? '' : 'bg-amber-50/40'}`}>
                    {selection && tx.purchase && <span aria-hidden="true">{selection.includes(tx.id) ? '☑' : '☐'}</span>}
                    <span className="flex-1 min-w-0 space-y-1.5">
                      <span className="block text-sm font-semibold text-slate-800 leading-snug break-words">{title || t('month_detail.missing_merchant')}</span>
                      {isPart(tx) ? <span className="block text-xs">{tx.paypal_plan.purchase.label} · {t('paypalPlan.part', { number: tx.paypal_plan.parts.find(p => p.id === tx.id)?.slot })}</span>
                        : tx.paypal_plan?.purchase && <span className="block text-sm">{t('paypalPlan.progress', { count: tx.paypal_plan.parts.length, remaining: fmt(tx.paypal_plan.remaining / 100) })}</span>}
                      {Boolean(tx.paypal_plan?.choices.length) && <span className="block text-sm underline">{t('paypalPlan.link')}</span>}
                      {tx.mandate_note && <span className="block text-sm text-violet-700 break-words">{tx.mandate_note}</span>}
                      {mandates.has(tx.id) && <span className="block text-xs text-slate-600">{t('sepa.mandateShort', { ref: mandates.get(tx.id) })}</span>}
                      {tx.transfer && <span className="block text-xs text-slate-600">{tx.account_name || tx.source_provider} → {tx.transfer.account}</span>}
                      {tx.transfer_candidates?.length > 0 && <span className="block text-xs font-medium text-violet-700">{t('month_detail.choose_transfer')}</span>}
                      <PaypalDetail tx={tx} />
                      {tx.paypal_candidates?.length > 0 && <span className="block text-xs font-medium text-violet-700">{t('month_detail.choose_paypal')}</span>}
                      {tx.budget_detail && tx.budget_detail !== title && <span className="block text-xs text-slate-600">{tx.budget_detail}</span>}
                      {tx.is_refund && <span className="block text-xs text-emerald-700">{t('month_detail.refund')}</span>}
                      {tx.outside_budget && !isPart(tx) && <span className="text-xs text-violet-700">{t(tx.amount < 0 ? 'dashboard.received' : 'dashboard.label')}</span>}
                      {tx.note && tx.note.trim() !== title && (
                        <span className="flex items-start gap-1 text-xs font-medium text-violet-700 -mt-1 break-words">
                          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="w-3.5 h-3.5 mt-px shrink-0" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M16.5 4.5l3 3L8 19H5v-3L16.5 4.5z" /></svg>
                          <span className="min-w-0">{tx.note}</span>
                        </span>
                      )}
                      <span className="flex items-center gap-2 flex-wrap">
                        <span className={`inline-flex items-center gap-1.5 h-7 px-2.5 rounded-full text-xs font-semibold border ${tx.category ? 'bg-slate-50 border-slate-200 text-slate-700' : 'bg-amber-50 border-amber-300 text-amber-800'}`}>
                          {tx.category ? <CategoryIcon compact name={tx.category} category={cat} /> : <span className="w-2 h-2 rounded-full bg-amber-500" />}
                          {tx.category ?? t('month_detail.to_categorize_chip')}
                          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.6} stroke="currentColor" className="w-3 h-3" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M6 9l6 6 6-6" /></svg>
                        </span>
                        <AccountTags bank={tx.bank_display_name || tx.source_provider} owner={owner}
                          beneficiary={tx.purchase && tx.expense_beneficiary_id !== tx.payer_id && tx.beneficiary_name}
                          shared={tx.purchase && tx.effective_type === 'shared' && !tx.is_joint_account} t={t} />
                        {kind === 'debit' && <span className="text-xs text-slate-500">{t('month_detail.tx_debit')}</span>}
                      </span>
                    </span>
                    <span className={`text-[15px] font-bold tabular-nums whitespace-nowrap ${tx.amount < 0 ? 'text-emerald-600' : 'text-slate-900'}`}>
                      {tx.amount < 0 ? `+${fmt(-tx.amount)}` : fmt(tx.transfer?.amount ?? tx.amount)}
                    </span>
                  </button>
                )
              })}
            </div>
          </section>
        ))
      )}

      {transactions.length > 0 && (
        <div className="flex justify-center pt-2">
          <button onClick={handleDeleteAll}
            className={`h-11 px-4 rounded-full text-sm transition ${armedAll ? 'bg-red-500 text-white font-semibold' : 'text-slate-500 hover:text-red-500'}`}>
            {armedAll ? t('month_detail.confirm_delete_all_btn') : t('month_detail.delete_all_month')}
          </button>
        </div>
      )}

      <TransactionSheet monthId={monthId} onRefundLinked={async () => { setOpenTx(null); await load() }} onManualLink={(id, mode) => matchTransaction(id, (source, target) => api.linkManually(source, target, mode))} onCompletePaypal={completePaypal} onMatchPaypal={id => matchTransaction(id, api.matchPaypal)} onMatchTransfer={id => matchTransaction(id, api.matchTransfer)} tx={openTx} categories={categories} t={t}
        onClose={() => setOpenTx(null)}
        onSave={fields => handleSave(openTx, fields)}
        onDelete={() => handleDelete(openTx)} />
    </div>
  )
}
