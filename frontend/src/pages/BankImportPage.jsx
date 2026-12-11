import { sepaDebit } from '../components/month/sepa'
import BankDetails from '../components/BankDetails'
import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { useFmt } from '../hooks/useFmt'

function formatDate(str) {
  if (!str) return ''
  const [y, m, d] = str.split('-')
  return `${d}/${m}/${y}`
}

export default function BankImportPage() {
  const { monthId } = useParams()
  const navigate    = useNavigate()
  const { t } = useTranslation()
  const fmt = useFmt()

  const [month,         setMonth]     = useState(null)
  const [transactions,  setTx]        = useState([])
  const [selected,      setSelected]  = useState(new Set())
  const [loading,       setLoading]   = useState(true)
  const [importing,     setImporting] = useState(false)
  const [error,         setError]     = useState(null)
  const [debitsOnly,    setDebitsOnly]= useState(true)

  const [review, setReview] = useState(null)
  const [choices, setChoices] = useState({})
  const [banks, setBanks] = useState([])
  const [connectionId, setConnectionId] = useState(null)

  useEffect(() => {
    let current = true
    async function load() {
      try {
        const [m, alreadyImported, status] = await Promise.all([
          api.getMonth(monthId),
          api.getMonthTransactions(monthId),
          api.getBankStatus(false),
        ])
        if (!current) return
        setMonth(m)
        setBanks(status.connections ?? [])
        if (status.connections?.length > 1 && !connectionId) return
        const id = connectionId || status.connections?.[0]?.id
        if (!id) throw new Error(t('settings.bank_connect_hint'))

        const bankName = status.connections.find(bank => bank.id === id)?.provider_name || ''
        const previousDetails = new Map(alreadyImported
          .filter(tx => !tx.source_provider || tx.source_provider === bankName)
          .map(tx => [tx.saltedge_id, tx.bank_details]))
        const isBpri = /\bBanque Populaire Rives de Paris\b|\bBPRI\b/i.test(bankName)
        const paypal = /^paypal\b/i.test(bankName)
        const importedIds = new Set(alreadyImported.filter(tx => !paypal || (tx.source_provider && tx.description?.trim() &&
          /^\d{4}-\d{2}-\d{2}$/.test(tx.date)))
          .flatMap(tx => [tx.saltedge_id, tx.paypal_id]))
        const fromDate = `${m.year}-${String(m.month).padStart(2, '0')}-01`
        const lastDay  = new Date(m.year, m.month, 0).getDate()
        const toDate   = `${m.year}-${String(m.month).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`
        const txs      = await api.getBankTransactions(fromDate, toDate, id)

        if (current) setTx(txs.map(tx => {
          const previous = previousDetails.get(tx.id)
          const addsFields = isBpri && Object.keys(tx.bank_details || {}).some(key => !Object.hasOwn(previous || {}, key))
          const canComplete = Boolean(Object.keys(tx.bank_details || {}).length &&
            (tx.linked_missing_details || (previousDetails.has(tx.id) && (!previous || addsFields))))
          return { ...tx, canComplete, already_imported: (tx.linked || importedIds.has(tx.id)) && !canComplete }
        }))
      } catch (e) {
        if (current) setError(e.message)
      } finally {
        if (current) setLoading(false)
      }
    }
    load()
    return () => { current = false }
  }, [monthId, connectionId, t])

  const displayed = transactions.filter(tx =>
    !tx.already_imported && (debitsOnly ? tx.is_debit : true)
  )
  const alreadyCount = transactions.filter(tx => tx.already_imported).length

  const toImport = displayed.filter(tx => selected.has(tx.id))
  const allDisplayedSelected = displayed.length > 0 && toImport.length === displayed.length

  function toggleAll() {
    const next = new Set(selected)
    for (const tx of displayed) {
      if (allDisplayedSelected) next.delete(tx.id)
      else next.add(tx.id)
    }
    setSelected(next)
  }

  function toggle(id) {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelected(next)
  }

  async function handleImport() {
    const batch = review ? transactions.filter(tx => review.some(item => item.id === tx.id)) : toImport
    if (!batch.length) return
    setImporting(true)
    try {
      const result = await api.importTransactions({
        month_id: parseInt(monthId),
        connection_id: connectionId || banks[0]?.id,
        transactions: batch.map(tx => ({
          ...(review?.find(item => item.id === tx.id)?.kind === 'card'
            ? { match_card_id: choices[tx.id] } : { match_transfer_id: review ? choices[tx.id] : undefined }),
          saltedge_id:  tx.id,
          currency:     tx.currency,
          date:         tx.date,
          description:  tx.description,
          amount:       tx.amount,
          account_id: tx.account_id,
          account_name: tx.account_name,
          is_card:      tx.is_card ?? false,
          is_debit:     tx.is_debit ?? true,
          detail:       tx.detail ?? null,
          bank_details: tx.bank_details ?? null,
          card_last4:   tx.card_last4 ?? null,
          purchase_date: tx.purchase_date ?? null,
        })),
      })
      if (result.review?.length) {
        setReview(result.review)
        setChoices({})
        setImporting(false)
        return
      }
      const msg = result.auto_categorized
        ? `?tab=transactions&imported=${result.imported}&auto=${result.auto_categorized}`
        : `?tab=transactions`
      navigate(`/months/${monthId}${msg}`, { replace: true })
    } catch (e) {
      setError(e.message)
      setImporting(false)
    }
  }

  if (loading) return (
    <div className="min-h-0 flex flex-1 items-center justify-center bg-slate-50">
      <div className="w-8 h-8 border-4 border-violet-200 border-t-violet-600 rounded-full animate-spin" />
    </div>
  )

  if (banks.length > 1 && !connectionId) return (
    <div className="p-5 space-y-3">
      <h1 className="font-semibold">{t('bank_import.choose_bank')}</h1>
      {banks.map(bank => (
        <button key={bank.id} className="block w-full rounded-xl bg-white p-3 text-left" onClick={() => {
          setLoading(true)
          setConnectionId(bank.id)
        }}>{bank.display_name || bank.provider_name}</button>
      ))}
      <button onClick={() => navigate(-1)}>{t('common.back')}</button>
    </div>
  )

  if (error) return (
    <div className="min-h-0 flex flex-1 items-center justify-center bg-slate-50 px-6">
      <div className="text-center">
        {error === 'Bank access expired' ? (
          <>
            <p className="text-slate-600 mb-4 text-sm">{t('bank_import.expired')}</p>
            <button onClick={() => navigate('/settings/bank')} className="w-full py-3 px-6 mb-3 rounded-2xl bg-violet-600 text-white font-semibold active:bg-violet-700 transition">{t('bank_import.btn_reconnect')}</button>
          </>
        ) : (
          <p className="text-red-500 mb-4 text-sm">{error}</p>
        )}
        <button onClick={() => navigate(-1)} className="text-violet-600 font-medium text-sm">{t('common.back')}</button>
      </div>
    </div>
  )

  if (review) return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 space-y-4">
      <h1 className="font-bold">{t('bank_import.review_credits')}</h1>
      <p className="text-sm">{t('bank_import.review_hint')}</p>
      {review.map(item => {
        const tx = transactions.find(row => row.id === item.id)
        return <label key={item.id} className="block rounded-xl bg-white p-3 space-y-2">
          <span className="block font-semibold">{fmt(tx.amount)} · {tx.account_name}</span>
          <span className="block text-sm">{formatDate(tx.date)} · {tx.description}</span>
          <select className="w-full min-h-11 border rounded-lg" value={choices[item.id] ?? ''}
            onChange={event => setChoices({ ...choices, [item.id]: Number(event.target.value) })}>
            <option value="" disabled>{t('bank_import.choose_credit')}</option>
            {item.options.map(option => <option key={option.id} value={option.id}>
              {item.kind === 'card' ? [option.account, option.category].filter(Boolean).join(' · ')
                : `${option.account} → ${tx.account_name}`} · {option.description} (#{option.id})
            </option>)}
            <option value="0">{t('bank_import.separate_credit')}</option>
          </select>
        </label>
      })}
      <button className="w-full min-h-11 bg-violet-600 rounded-xl text-white" onClick={handleImport}
        disabled={importing || review.some(item => choices[item.id] === undefined)}>
        {t('bank_import.confirm_credits')}
      </button>
      <button className="w-full min-h-11 text-violet-700" disabled={importing}
        onClick={() => navigate(`/months/${monthId}?tab=transactions`, { replace: true })}>
        {t('bank_import.review_later')}
      </button>
    </div>
  )

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto pb-4">

        {/* Header */}
        <div className="bg-gradient-to-r from-violet-600 to-indigo-600 safe-top px-4 pb-4">
          <div className="max-w-2xl mx-auto flex items-center gap-3">
            <button
              onClick={() => navigate(-1)}
              aria-label={t('common.back')}
              className="w-11 h-11 rounded-full bg-white/20 flex items-center justify-center active:bg-white/30 transition shrink-0"
            >
              <svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="white" className="w-5 h-5">
                <path strokeLinecap="round" strokeLinejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
              </svg>
            </button>
            <div>
              <h1 className="text-lg font-bold text-white">{t('bank_import.title')}</h1>
              <p className="text-violet-200 text-xs">{month?.label}</p>
            </div>
          </div>
        </div>

        <div className="max-w-2xl mx-auto px-4 pt-4 space-y-3">

          {/* Filter bar */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              onClick={() => setDebitsOnly(!debitsOnly)}
              className={`min-h-11 text-xs px-3 py-1.5 rounded-full font-medium transition ${
                debitsOnly ? 'bg-violet-100 text-violet-700' : 'bg-slate-100 text-slate-600'
              }`}
            >
              {debitsOnly ? t('bank_import.debits_only') : t('bank_import.all_transactions')}
            </button>
            {displayed.length > 0 && (
              <button onClick={toggleAll} className="min-h-11 px-2 text-xs text-violet-600 font-medium">
                {allDisplayedSelected ? t('bank_import.deselect_all') : t('bank_import.select_all')}
              </button>
            )}
          </div>

          {displayed.length === 0 ? (
            <div className="bg-white rounded-2xl p-10 text-center border border-slate-100">
              <div className="text-3xl mb-3">🏦</div>
              <p className="font-semibold text-slate-700 mb-1">{t('bank_import.no_transactions')}</p>
              <p className="text-slate-400 text-sm">{t('bank_import.no_transactions_hint', { month: month?.label })}</p>
            </div>
          ) : (
            <div className="bg-white rounded-2xl border border-slate-100 overflow-hidden divide-y divide-slate-50">
              {displayed.map(tx => (
                <div key={tx.id}>
                  <label
                    className={`w-full min-h-11 cursor-pointer flex items-center gap-3 px-4 py-3.5 text-left transition ${
                      selected.has(tx.id) ? 'bg-violet-50' : 'active:bg-slate-50'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={selected.has(tx.id)}
                      onChange={() => toggle(tx.id)}
                      className="w-5 h-5 shrink-0 accent-violet-600"
                    />

                    <span className="flex-1 min-w-0">
                      <span className="flex items-center gap-1.5">
                        <span className="text-sm font-medium text-slate-800 truncate">{sepaDebit(tx)?.name || tx.description || t('month_detail.missing_merchant')}</span>
                        {tx.is_card && (
                          <span className="shrink-0 text-[10px] font-bold px-1.5 py-0.5 rounded-md bg-slate-100 text-slate-500">CB</span>
                        )}
                      </span>
                      {tx.canComplete && <span className="block text-xs text-violet-700">{t('bank_details.complete')}</span>}
                      {tx.detail && <span className="block text-xs text-slate-600 break-words">{tx.detail}</span>}
                      <span className="block text-xs text-slate-600 mt-0.5">
                        {formatDate(tx.date) || t('month_detail.missing_date')} · {tx.account_name}
                      </span>
                    </span>

                    <span className={`text-sm font-bold tabular-nums shrink-0 ${
                      tx.is_debit ? 'text-slate-800' : 'text-emerald-600'
                    }`}>
                      {tx.is_debit ? '' : '+'}{fmt(tx.amount)}
                    </span>
                  </label>
                  <BankDetails details={tx.bank_details} sepa={sepaDebit(tx)} original={tx.description} />
                </div>
              ))}
            </div>
          )}

          {alreadyCount > 0 && (
            <p className="text-xs text-slate-400 text-center">
              {t('bank_import.already_imported', { count: alreadyCount })}
            </p>
          )}

        </div>
      </div>

      {toImport.length > 0 && (
        <div className="shrink-0 bg-white border-t border-slate-100 px-4 py-3 lg:pb-safe">
          <div className="max-w-2xl mx-auto">
            <button
              onClick={handleImport}
              disabled={importing}
              className="w-full py-4 rounded-2xl bg-violet-600 text-white font-semibold active:bg-violet-700 transition disabled:opacity-60"
            >
              {importing
                ? t('bank_import.btn_importing')
                : t('bank_import.btn_import', { count: toImport.length })}
            </button>
          </div>
        </div>
      )}

    </>
  )
}
