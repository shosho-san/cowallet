import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { useFmt } from '../hooks/useFmt'

export default function BudgetMonthExpenses({ month, memberKey, initiallyOpen }) {
  const { t } = useTranslation()
  const fmt = useFmt()
  const [open, setOpen] = useState(initiallyOpen)
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!open || detail) return
    let active = true
    setError(false)
    api.getMonth(month.id).then(result => { if (active) setDetail(result) })
      .catch(() => { if (active) setError(true) })
    return () => { active = false }
  }, [open, detail, month.id, attempt])

  return (
    <section className="rounded-xl border border-slate-200">
      <button type="button" aria-expanded={open} aria-controls={`budget-month-${month.id}`}
        className="flex w-full items-center justify-between gap-2 p-3 text-left" onClick={() => setOpen(!open)}>
        <span className="font-semibold">{month.label}</span>
        <span>{fmt(month[`${memberKey}_due`])} <span aria-hidden="true">{open ? '▴' : '▾'}</span></span>
      </button>
      {open && <div id={`budget-month-${month.id}`} className="border-t px-3 py-2">
        {error ? <div role="alert">{t('budget.detail_error')} <button type="button" className="underline"
          onClick={() => setAttempt(n => n + 1)}>{t('chargeform.payment_retry')}</button></div>
          : !detail ? <p role="status">{t('budget.loading')}</p>
          : <>
            <p className="text-sm">{t('budget.split_basis', { total: fmt(detail.total), percent: detail[`${memberKey}_share`] })}</p>
            {detail.charges.length === 0 && <p className="py-2 text-sm">{t('budget.no_charges')}</p>}
            <ul className="divide-y">
              {detail.charges.map(c => <li key={c.id} className="py-2">
                <a className="flex items-baseline justify-between gap-2 py-1 underline"
                  href={`/months/${month.id}?charge=${c.id}`}>
                  <span>{c.label}</span><strong className="whitespace-nowrap">{fmt(c.actual_amount ?? c.amount)}</strong>
                </a>
                <span className="text-sm text-slate-600">{c.category} · {t(c.actual_amount != null ? 'budget.recorded' : 'budget.planned')}</span>
                {c.linked_transaction && <a className="block py-1 text-sm underline"
                  href={`/months/${month.id}?tab=transactions&transaction=${c.linked_transaction.id}`}>
                  {t('chargeform.payment_open', { amount: fmt(c.linked_transaction.amount) })}
                </a>}
              </li>)}
            </ul>
          </>}
      </div>}
    </section>
  )
}
