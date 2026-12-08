import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useFmt } from '../../hooks/useFmt'
import { balanceLabel } from '../../utils/repaymentLabel'
import SpendingOverview from './SpendingOverview'
import { dayLabel, transactionListLabel } from './transactions'

export default function MonthOverview({ month }) {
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
    read(api.getMonthSpending(month.id), setRecent)
    return () => { active = false }
  }, [month.id, attempt])
  const link = tab => `/months/${month.id}?tab=${tab}`
  const retry = <button className="hit underline" onClick={() => setAttempt(n => n + 1)}>{t('months.btn_retry')}</button>
  const external = report?.outstanding || []
  const shared = report?.outstanding_shared || []
  function pendingRows(rows, title, outside) {
    if (!rows.length) return null
    const total = rows.reduce((sum, row) => sum + row.remaining, 0)
    return <section className="space-y-1">
      <h3 className="flex items-baseline justify-between gap-2 font-semibold">
        <span>{title}</span><strong className="tabular-nums">{fmt(total / 100)}</strong>
      </h3>
      {rows.map(row => {
        const owner = outside ? (row.joint ? t('net.joint') : row.owner || row.account)
          : report.members[row.payer === report.first ? report.second : report.first] + ' → ' + report.members[row.payer]
        return <Link key={row.id} className="cw-ledger" to={`/months/${row.month_id}?tab=transactions&transaction=${row.id}`}>
          <span className="min-w-0"><strong className="block break-words">
            {transactionListLabel({ description: row.label }) || t('month_detail.missing_merchant')}
          </strong><small>{[dayLabel(row.date, i18n.language, t('month_detail.missing_date')), owner].filter(Boolean).join(' · ')}</small></span>
          <strong className="shrink-0 tabular-nums">{fmt(row.remaining / 100)}</strong>
        </Link>
      })}
    </section>
  }
  return <section className="cw-overview space-y-4">
    <section className="cw-disclosure space-y-3">
      <h2 className="cw-title">{t('dashboard.title')}</h2>
      {report ? <>
        {pendingRows(external, t('dashboard.external'), true)}
        {pendingRows(shared, t('dashboard.shared'), false)}
        {!external.length && !shared.length && <p>{t('dashboard.empty')}</p>}
        <Link className="hit text-sm underline" to={link('reimbursements')}>
          {t('design.together')} · {balanceLabel(t, user?.userId, report, fmt)} →
        </Link>
      </> : report === null ? retry : <p role="status">…</p>}
    </section>
    {recent ? <SpendingOverview key={month.id} month={month} data={recent} userId={user?.userId} />
      : recent === null ? retry : <p role="status">…</p>}
    <div className="flex flex-wrap gap-4 text-sm underline">
      <Link className="hit" to={link('charges')}>{t('design.openForecast')}</Link>
      <Link className="hit" to="/history">{t('nav.history')}</Link>
      <Link className="hit" to="/search">{t('search.title')}</Link>
      <Link className="hit" to="/settings">{t('nav.settings')}</Link>
    </div>
  </section>
}

