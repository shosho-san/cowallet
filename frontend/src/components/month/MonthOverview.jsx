import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useFmt } from '../../hooks/useFmt'
import { balanceLabel } from '../../utils/repaymentLabel'
import { mandateHints } from './sepa'
import { dayLabel, transactionListLabel, txDay } from './transactions'

export default function MonthOverview({ month, bva }) {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const fmt = useFmt()
  const [report, setReport] = useState()
  const [recent, setRecent] = useState()
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    async function read(request, update) {
      try { const data = await request; if (active) update(data) }
      catch { if (active) update(null) }
    }
    read(api.reimbursements(month.id), setReport)
    read(api.getMonthTransactions(month.id), setRecent)
    return () => { active = false }
  }, [month.id, attempt])
  const mandates = mandateHints(recent || [])
  const link = tab => `/months/${month.id}?tab=${tab}`
  const retry = <button className="hit underline" onClick={() => setAttempt(n => n + 1)}>{t('months.btn_retry')}</button>
  return <section className="cw-overview space-y-4">
    <div className="grid gap-3 md:grid-cols-2">
      <div className="cw-feature">
        <h2>{t('month_detail.spent_to_date')}</h2>
        <p className="cw-number">{bva?.has_transactions ? fmt(bva.total_actual) : '—'}</p>
        <p>{bva?.has_transactions ? month.label : t(bva ? 'design.noImports' : 'design.noData')}</p>
      </div>
      <Link to={link('reimbursements')} className="cw-balance">
        <h2>{t('design.together')} →</h2>
        <p className="text-xl font-semibold mt-3">{report ? balanceLabel(t, user?.userId, report, fmt) : report === null ? t('design.noData') : '…'}</p>
      </Link>
    </div>
    <details className="cw-disclosure"><summary>{t('joint.title')} · {bva?.joint_forecast ? fmt(bva.joint_forecast.planned / 100) : '…'}</summary>
      <Link className="hit underline" to={link('charges')}>{t('design.openForecast')} →</Link>
    </details>
    <div className="flex items-center justify-between gap-3"><h2 className="cw-title">{t('design.recent')}</h2>
      <Link className="hit text-sm underline" to={link('transactions')}>{t('design.viewAll')}</Link></div>
    {recent === null ? retry : recent === undefined ? <p role="status">…</p> : recent.length === 0 ? <p>{t('design.noImports')}</p> :
      [...recent].sort((a,b) => (txDay(b) || '').localeCompare(txDay(a) || '') || b.id-a.id).slice(0,5).map(tx =>
        <Link key={tx.id} className="cw-ledger" to={link('transactions') + '&transaction=' + tx.id}>
          <div className="min-w-0"><strong className="block break-words">{transactionListLabel(tx) || t('month_detail.missing_merchant')}</strong>
            {tx.mandate_note && <p className="text-sm break-words">{tx.mandate_note}</p>}
            <small>{[dayLabel(txDay(tx), i18n.language, t('month_detail.missing_date')),tx.bank_display_name,
              tx.is_joint_account ? t('month_detail.joint_account_tag') : tx.payer_name,
              mandates.has(tx.id) && t('sepa.mandateShort', { ref: mandates.get(tx.id) })].filter(Boolean).join(' · ')}</small></div>
          <strong className="whitespace-nowrap">{tx.transfer ? '↔ ' : tx.amount < 0 ? '+ ' : '− '}{fmt(Math.abs(tx.transfer?.amount ?? tx.amount))}</strong>
        </Link>)}
    <div className="flex flex-wrap gap-4 text-sm underline"><Link className="hit" to="/history">{t('nav.history')}</Link>
      <Link className="hit" to="/months">{t('nav.months')}</Link><Link className="hit" to="/settings">{t('nav.settings')}</Link></div>
  </section>
}
