import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useFmt } from '../../hooks/useFmt'
import { balanceLabel } from '../../utils/repaymentLabel'
import SpendingOverview from './SpendingOverview'

export default function MonthOverview({ month, bva }) {
  const { t } = useTranslation()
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
  const household = <>
      <Link to={link('reimbursements')} className="cw-balance block">
        <h2>{t('design.together')} →</h2>
        <p className="text-xl font-semibold mt-3">{report ? balanceLabel(t, user?.userId, report, fmt) : report === null ? t('design.noData') : '…'}</p>
      </Link>
    <details className="cw-disclosure"><summary>{t('joint.title')} · {bva?.joint_forecast ? fmt(bva.joint_forecast.planned / 100) : '…'}</summary>
      <Link className="hit underline" to={link('charges')}>{t('design.openForecast')} →</Link>
    </details>
  </>
  return <section className="cw-overview space-y-4">
    {recent ? <SpendingOverview key={month.id} month={month} data={recent} userId={user?.userId} forecast={bva?.joint_forecast}>
      {household}
    </SpendingOverview> : <>{recent === null ? retry : <p role="status">…</p>}{household}</>}

    <div className="flex flex-wrap gap-4 text-sm underline"><Link className="hit" to="/history">{t('nav.history')}</Link>
      <Link className="hit" to="/search">{t('search.title')}</Link><Link className="hit" to="/settings">{t('nav.settings')}</Link></div>
  </section>
}

